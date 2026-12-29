"""Durable workflow adapter. Each dispatch advances at most one checkpoint."""

import json
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

import psutil
from fastapi import HTTPException
from sqlalchemy.exc import OperationalError

from automation.definitions import (
    Definition,
    Limits,
    actions,
    gates,
    global_actions,
    occurrences,
)
from backend import sales, studio
from backend.db import engine, rows
from backend.team import check
from intelligence import execution
from intelligence.briefing import briefing
from intelligence.commercial import last
from intelligence.score import calculate
from scripts.snapshot import copy

terminal = {"COMPLETED", "COMPLETED_WITH_ERRORS", "CANCELLED", "FAILED"}
job_state = {
    "QUEUED": "PENDING",
    "RETRY_SCHEDULED": "PENDING",
    "COMPLETED_WITH_ERRORS": "COMPLETED",
}


def now():
    return int(time.time())


def one(c, sql, *args):
    return c.exec_driver_sql(sql, args).scalar()


def limits(c):
    return Limits.model_validate_json(one(c, "select limits from pilot"))


def notify(c, key, message):
    c.exec_driver_sql(
        "insert or ignore into notice(key,message) values(?,?)", (key, message)
    )


def event(c, r, state, msg="", step=None, actor=None):
    c.exec_driver_sql(
        "insert into flight_event(run,step,state,message,actor) values(?,?,?,?,?)",
        (r, step, state, msg, actor),
    )


def state(c, r, status, msg="", step=None, delay=0, actor=None):
    old = one(c, "select state from flight where id=?", r)
    check(old and old not in terminal, "Run already closed", 409)
    done = status in terminal
    c.exec_driver_sql(
        "update flight set state=?,finished=? where id=?",
        (status, now() if done else None, r),
    )
    c.exec_driver_sql(
        "update job set state=?,due=?,updated=unixepoch(),note=? where id=?",
        (job_state.get(status, status), now() + delay, msg or status, r),
    )
    if done:
        c.exec_driver_sql(
            "update checkpoint set state='CANCELLED',finished=unixepoch() where run=? and state not in ('COMPLETED','FAILED','SKIPPED','CANCELLED')",
            (r,),
        )
    if done or status == "WAITING_APPROVAL":
        notify(c, f"{r}:{status}:{step}", f"Run #{r} · {status} · {msg}")
    event(c, r, status, msg, step, actor)


def definition(c, f, v):
    return Definition.model_validate_json(
        one(c, "select data from revision where flow=? and version=?", f, v)
    )


def targets(c, d, bid=None):
    if d.steps[0].action in global_actions:
        return [None]
    return [
        x[0]
        for x in c.exec_driver_sql(
            """select b.id from business b join sales_opportunity o on o.bid=b.id where archived=0 and (? is null or b.id=?) and (?='[]' or b.id in (select value from json_each(?))) and (?='' or lower(town)=lower(?)) and (?='' or lower(industry)=lower(?)) and (?='' or stage=?) order by b.id limit ?""",
            (
                bid,
                bid,
                json.dumps(d.ids),
                json.dumps(d.ids),
                d.town,
                d.town,
                d.industry,
                d.industry,
                d.stage,
                d.stage,
                d.limit,
            ),
        )
    ]


def capacity(c):
    return (
        one(c, "select count(*) from flight where finished is null")
        < limits(c).capacity
    )


def enqueue(c, f, origin, bid=None):
    fid = f["id"]
    old = one(c, "select id from flight where flow=? and origin=?", fid, origin)
    if old:
        return old
    check(
        f["active"] and one(c, "select mode from pilot") == "Active",
        "Automation paused",
        409,
    )
    check(capacity(c), "Workflow queue full", 409)
    d = definition(c, fid, f["version"])
    ids = targets(c, d, bid)
    r = c.exec_driver_sql(
        "insert into job(kind,note,due,request) values('Workflow','Queued',unixepoch(),?)",
        (f"pilot:{fid}:{origin}",),
    ).lastrowid
    c.exec_driver_sql(
        "insert into flight(id,flow,version,actor,origin,state) values(?,?,?,?,?,'PENDING')",
        (r, fid, f["version"], f["actor"], origin),
    )
    event(c, r, "PENDING", origin)
    for target in ids:
        for n, s in enumerate(d.steps, 1):
            c.exec_driver_sql(
                "insert into checkpoint(run,bid,position,action) values(?,?,?,?)",
                (r, target, n, s.action),
            )
    state(c, r, "QUEUED" if ids else "COMPLETED", f"{len(ids)} targets")
    return r


def sample():
    return (
        psutil.Process().memory_info().rss // 1048576,
        psutil.virtual_memory().available // 1048576,
    )


def ready(c):
    if one(c, "select mode from pilot") != "Active":
        return False
    cfg = limits(c)
    rss, free = sample()
    if not one(
        c,
        "select 1 from resource_sample where created>unixepoch()-60 order by id desc limit 1",
    ):
        c.exec_driver_sql(
            "insert into resource_sample(rss,available) values(?,?)", (rss, free)
        )
        c.exec_driver_sql(
            "delete from resource_sample where id<=(select max(id)-1440 from resource_sample)"
        )
        checks = [
            (
                "Overdue task",
                "select id as n from work where due<unixepoch() and state in ('PENDING','IN_PROGRESS')",
            ),
            (
                "Expired evidence",
                "select bid as n from lead_snapshot where json_extract(data,'$.stale')=1",
            ),
            ("Expired document", "select doc as n from studio where state='EXPIRED'"),
            (
                "Renewal",
                "select bid as n from client where renewal<=date('now','+30 days') and status not in ('COMPLETED','CANCELLED')",
            ),
        ]
        for label, sql in checks:
            c.exec_driver_sql(
                f"insert or ignore into notice(key,message) select ?||n,?||n from ({sql})",
                (label, label + " #"),
            )
        c.exec_driver_sql("""insert or ignore into signal(flow,version,kind,bid,origin)
        select f.id,f.version,'Renewal',l.bid,'renewal:'||l.bid||':'||l.renewal from flow f cross join client l where f.active and f.trigger='Renewal' and l.renewal<=date('now','+30 days') and l.status not in ('COMPLETED','CANCELLED')""")
    if free < cfg.minimum_mb or rss > cfg.maximum_mb:
        notify(
            c,
            "memory:" + str(now() // 3600),
            "Memory threshold reached. Dispatch deferred.",
        )
        return False
    return True


def dispatch(c):
    if not ready(c):
        return False
    t = now()
    for f in rows(
        c, "select * from flow where active and next<=? order by next limit 10", t
    ):
        d = definition(c, f["id"], f["version"])
        slots, nxt = occurrences(d, f["next"], t)
        for slot in slots:
            if not capacity(c):
                return True
            enqueue(c, f, f"schedule:{f['version']}:{slot}")
        c.exec_driver_sql("update flow set next=? where id=?", (nxt, f["id"]))
    for e in rows(
        c,
        "select * from signal where processed=0 order by id limit ?",
        limits(c).events,
    ):
        if not capacity(c):
            break
        f = rows(
            c,
            "select * from flow where id=? and active and version=?",
            e["flow"],
            e["version"],
        )
        if f and e["bid"] and definition(c, e["flow"], e["version"]).allowed(t):
            enqueue(c, f[0], f"{e['kind']}:{e['id']}", e["bid"])
        c.exec_driver_sql("update signal set processed=1 where id=?", (e["id"],))
    return True


def fingerprint(c, x):
    bid = x["bid"]
    records = [
        x["run"],
        x["id"],
        x["action"],
        one(
            c,
            "select v.data from revision v join flight f on f.flow=v.flow and f.version=v.version where f.id=?",
            x["run"],
        ),
    ]
    if x["action"] == "A05":
        records.append(rows(c, "select settings from audit_config"))
    if bid:
        for sql in [
            "select * from business where id=?",
            "select * from sales_opportunity where bid=?",
            "select data from lead_review where bid=?",
            "select * from suppression where bid=?",
            "select * from channel where bid=? order by id",
            "select data from lead_snapshot where bid=?",
            "select data from package_version where bid=? order by version desc limit 1",
            "select id,decision,amendment from service_match where current and bid=?",
            "select s.doc,s.state,s.version,s.archived,e.checksum from studio s join document d on s.doc=d.id join edition e on e.doc=s.doc and e.version=s.version where d.bid=? order by s.doc",
            "select id from audit where bid=? order by id desc limit 1",
        ]:
            records.append(rows(c, sql, bid))
    records.append(
        rows(c, "select version from scoring_rule order by version desc limit 1")
    )
    records.append(rows(c, "select id,version from service order by id"))
    records.append(rows(c, "select data from studio_setting where name='brand'"))
    return studio.checksum(studio.encode(records))


def pause_for(c, x, why):
    c.exec_driver_sql(
        "update checkpoint set state='WAITING_APPROVAL',approval=null,error=? where id=?",
        (why, x["id"]),
    )
    state(c, x["run"], "WAITING_APPROVAL", why, x["id"])


def drafts(c, x):
    return [
        json.loads(a["result"])["doc"]
        for a in rows(
            c,
            "select result from checkpoint where run=? and bid=? and state='COMPLETED' and action in ('A13','A14','A25')",
            x["run"],
            x["bid"],
        )
    ]


def allowed(c, b, lead):
    return bool(
        lead.get("eligible_value")
        and not lead.get("duplicate")
        and not b["archived"]
        and not b["paused"]
        and sales.permitted(c, b["id"])
        and b["stage"] not in sales.closed
    )


def run_local(c, u, x, b, s, lead):
    if s.action.startswith("F"):
        from backend.capital import automate

        check(u["id"] == 1 and "finance" in u["rights"])
        return automate(c, u, s.action)
    k = s.action
    bid = x["bid"]
    r = x["run"]
    if k == "A02":
        return {"duplicate": lead.get("duplicate", False)}
    if k == "A03":
        return {
            "identity": bool(b["name"].strip() and b["identity"]),
            "website": bool(b["url"]),
        }
    if k == "A07":
        return {
            "expired": bool(
                lead.get("stale")
                or lead.get("expired_review")
                or lead.get("expired_assessment")
            )
        }
    if k == "A08":
        return {a: lead.get(a) for a in ("score", "confidence", "coverage")}
    if k == "A09":
        return {"qualification": lead["state"], "next": lead["action"]}
    if k == "A10":
        return {"services": lead["services"]}
    if k == "A11":
        return {"estimate_cents": lead["value"], "eligible": lead["eligible_value"]}
    if k == "Ready":
        return {"eligible": True}
    if k == "A12":
        check(
            b["stage"]
            in (
                "Discovered",
                "Researching",
                "Qualified",
                "Proposal preparation",
                "Proposal ready",
            ),
            "Review current stage",
            409,
        )
        if b["stage"] in ("Discovered", "Researching"):
            sales.move(c, u, b, "Qualified", "Approved workflow")
        c.exec_driver_sql(
            "update sales_opportunity set estimate=?,priority=? where bid=?",
            (lead["value"], "High" if lead["base"] >= 75 else "Normal", bid),
        )
        return {"updated": bid}
    if k in ("A13", "A14", "A25"):
        package = (
            one(c, "select max(version) from package_version where bid=?", bid)
            if k != "A25"
            else None
        )
        kind = {"A13": "Proposal", "A14": "Quotation", "A25": "Progress report"}[k]
        doc = studio.prepare(
            c,
            u,
            studio.Create(
                bid=bid, kind=kind, package=package, key=f"workflow-{r}-{x['id']}"
            ),
        )
        return {"doc": doc, "version": 1}
    if k == "Review":
        return {"reviewed": drafts(c, x)}
    if k in ("A17", "A18"):
        wid = sales.task(
            c,
            bid,
            u["id"],
            f"Internal sales review · workflow #{r}",
            "Follow-up" if k == "A17" else "Task",
            now() + 86400 * s.days,
            origin=f"pilot:{x['id']}",
        )
        return {"task": wid}
    if k == "A19":
        return {
            "pending": one(
                c,
                "select count(*) from studio join document on document.id=studio.doc where bid=? and state='PENDING_APPROVAL'",
                bid,
            )
        }
    if k == "A20":
        return {
            "offers": rows(
                c,
                "select id,status,expiry from offer where bid=? order by id desc limit 10",
                bid,
            )
        }
    if k == "A22":
        return {"renewal": one(c, "select renewal from client where bid=?", bid)}
    if k == "A23":
        studio.expire(c)
        return {"expired": one(c, "select count(*) from studio where state='EXPIRED'")}
    if k == "A26":
        report = briefing(c)
        c.exec_driver_sql(
            "insert or ignore into briefing(job,data) values(?,?)",
            (r, json.dumps(report)),
        )
        return {
            "pipeline": report["pipeline"],
            "counts": {k: len(v) for k, v in report["groups"].items()},
        }
    if k == "A27":
        return {
            e["id"]: {k: len(v) for k, v in sales.briefing(c, e["id"]).items()}
            for e in rows(c, "select id from employee where status='Active'")
        }
    if k == "A30":
        check(one(c, "pragma quick_check") == "ok", "Database check failed", 409)
        return {"database": "ok", "rss_mb": sample()[0]}
    raise ValueError("Unregistered action")


def advance(c, x, status, result):
    r = x["run"]
    c.exec_driver_sql(
        "update checkpoint set state=?,result=?,error=null,finished=unixepoch() where id=?",
        (status, json.dumps(result), x["id"]),
    )
    event(c, r, status, x["action"], x["id"])
    finish(c, r)


def finish(c, r):
    if one(
        c,
        "select id from checkpoint where run=? and state in ('PENDING','INTERRUPTED','RETRY_SCHEDULED')",
        r,
    ):
        state(c, r, "QUEUED")
    else:
        failed = one(
            c, "select count(*) from checkpoint where run=? and state='FAILED'", r
        )
        state(
            c,
            r,
            "COMPLETED_WITH_ERRORS" if failed else "COMPLETED",
            f"{failed} failed steps · {one(c, 'select count(*) from checkpoint where run=? and state=?', r, 'SKIPPED')} skipped",
        )


def fail(c, x, d, why, retry=False, review=False):
    r = x["run"]
    if retry and x["attempts"] <= d.retries:
        delay = min(120, 2 ** x["attempts"] * 5)
        c.exec_driver_sql(
            "update checkpoint set state='RETRY_SCHEDULED',error=? where id=?",
            (why, x["id"]),
        )
        state(c, r, "RETRY_SCHEDULED", why, x["id"], delay)
    elif (review or d.failure == "Review") and x["attempts"] < d.retries + 2:
        pause_for(c, x, why)
    else:
        c.exec_driver_sql(
            "update checkpoint set state='FAILED',error=?,finished=unixepoch() where id=?",
            (why, x["id"]),
        )
        event(c, r, "FAILED", why, x["id"])
        if d.failure in ("Stop", "Review"):
            state(c, r, "FAILED", why, x["id"])
        else:
            if d.failure == "Skip record":
                c.exec_driver_sql(
                    "update checkpoint set state='SKIPPED',finished=unixepoch(),error='Earlier step failed' where run=? and bid is ? and state='PENDING'",
                    (r, x["bid"]),
                )
            finish(c, r)


def directory():
    return Path(engine.url.database).resolve().parent / "backups"


def verify(path):
    check(
        not path.parent.is_symlink()
        and path.resolve().parent == path.parent
        and path.is_file()
        and not path.is_symlink(),
        "Missing backup",
        409,
    )
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        check(
            db.execute("pragma integrity_check").fetchone() == ("ok",)
            and not db.execute("pragma foreign_key_check").fetchall()
            and not db.execute(
                "select id from employee where token is not null union all select id from owner where token is not null"
            ).fetchall(),
            "Snapshot verification failed",
            409,
        )
        for raw, h in db.execute("select data,checksum from edition"):
            check(studio.checksum(raw) == h, "Edition checksum failed", 409)
        if db.execute("select 1 from sqlite_master where name='bill'").fetchone():
            for raw, h, n in db.execute(
                "select snapshot,digest,cents from bill join document on doc=document.id"
            ):
                check(
                    studio.checksum(raw) == h
                    and json.loads(raw)["totals"]["total"] == n,
                    "Invoice integrity failed",
                    409,
                )


def backup(x):
    root = directory()
    root.mkdir(mode=0o700, exist_ok=True)
    check(
        not root.is_symlink() and root.resolve().parent == root.parent,
        "Unsafe backup path",
        409,
    )
    dest = root / ("verified-" + str(x["id"]) + "-" + x["backup_key"] + ".db")
    if not dest.exists():
        import shutil

        size = Path(engine.url.database).stat().st_size
        check(
            shutil.disk_usage(root).free > max(100 * 1024**2, size * 3),
            "Insufficient backup space",
            409,
        )

        import uuid

        tmp = root / (uuid.uuid4().hex + ".part")
        try:
            copy(engine.url.database, tmp, quiet=True)
            with closing(sqlite3.connect(tmp)) as db:
                with db:
                    db.execute("update pilot set mode='Paused'")
            verify(tmp)
            os.replace(tmp, dest)
        finally:
            tmp.unlink(missing_ok=True)
    verify(dest)
    return dest


def recover(c):
    # A website read commits before its workflow checkpoint. Reconcile it by ID.
    for x in rows(
        c,
        """select p.*,a.state outcome from checkpoint p join flight t on t.id=p.run
        join audit a on a.id=p.audit where t.state='RUNNING' and p.state='RUNNING'
        and a.state in ('COMPLETED','PARTIAL')""",
    ):
        event(c, x["run"], "INTERRUPTED", "Recovered committed audit", x["id"])
        advance(c, x, "COMPLETED", dict(audit=x["audit"], state=x["outcome"]))

    for r in rows(c, "select id from flight where state='RUNNING'"):
        rid = r["id"]
        event(c, rid, "INTERRUPTED", "Restart recovery")
        c.exec_driver_sql(
            "update checkpoint set state='INTERRUPTED',approval=null where run=? and state='RUNNING'",
            (rid,),
        )
        state(c, rid, "QUEUED", "Recovered from interruption")
    for x in rows(
        c,
        "select p.* from checkpoint p join audit a on a.id=p.audit where a.state='RUNNING'",
    ):
        execution.cancel(c, x["audit"])
        if one(c, "select finished from flight where id=?", x["run"]) is None:
            pause_for(c, x, "Interrupted website read. Reconcile and authorise again.")


def claim(c, r):
    row = rows(
        c,
        "select t.*,f.active from flight t join flow f on f.id=t.flow where t.id=? and t.finished is null",
        r,
    )
    if not row:
        return
    run = row[0]
    if run["state"] not in ("QUEUED", "RETRY_SCHEDULED"):
        return
    if one(c, "select mode from pilot") != "Active":
        state(c, r, "QUEUED", "Dispatch suspended")
        return
    if not run["active"]:
        state(c, r, "PAUSED")
        return
    check(
        run["actor"] == 1 and one(c, "select id from owner") == 1, "Owner unavailable"
    )
    d = definition(c, run["flow"], run["version"])
    if run["started"] and now() - run["started"] >= d.timeout:
        state(c, r, "FAILED", "Workflow timeout")
        return
    if d.end and now() > d.stamp(d.end):
        state(c, r, "CANCELLED", "End of execution window")
        return
    if not d.allowed(now()):
        state(c, r, "QUEUED", "Outside execution hours", delay=60)
        return
    xs = rows(
        c,
        "select * from checkpoint where run=? and state in ('PENDING','INTERRUPTED','RETRY_SCHEDULED') order by id limit 1",
        r,
    )
    if not xs:
        finish(c, r)
        return
    x = xs[0]
    s = d.steps[x["position"] - 1]
    c.exec_driver_sql(
        "update flight set started=coalesce(started,unixepoch()),state='RUNNING' where id=?",
        (r,),
    )
    if x["action"] not in global_actions and not x["bid"]:
        advance(c, x, "SKIPPED", "Record removed")
        return
    if any(
        one(
            c,
            "select state from checkpoint where run=? and bid is ? and position=?",
            r,
            x["bid"],
            i,
        )
        != "COMPLETED"
        for i in s.after
    ):
        advance(c, x, "SKIPPED", "Dependency incomplete")
        return
    c.exec_driver_sql(
        "update checkpoint set state='RUNNING',started=unixepoch() where id=?",
        (x["id"],),
    )
    event(c, r, "RUNNING", s.action, x["id"])
    return x, d, s


def process(r):
    with engine.begin() as c:
        c.exec_driver_sql("begin immediate")
        work = claim(c, r)
    if not work:
        return
    x, d, s = work
    k = s.action
    bid = x["bid"]
    try:
        with engine.begin() as c:
            c.exec_driver_sql("begin immediate")
            if one(c, "select state from flight where id=?", r) != "RUNNING":
                return
            if one(c, "select mode from pilot") != "Active":
                c.exec_driver_sql(
                    "update checkpoint set state='PENDING' where id=?", (x["id"],)
                )
                state(c, r, "QUEUED")
                return
            u = studio.permission(c, 1)
            c.exec_driver_sql("update pilot set internal=1")
            b = lead = None
            if bid:
                b = sales.business(c, u, bid)
                calculate(c, b)
                lead = last(c, "lead_snapshot", bid)
                condition = {
                    "Always": True,
                    "Website": bool(b["url"]),
                    "Qualified": lead["state"]
                    in (
                        "Qualified",
                        "High-priority opportunity",
                        "Ready for proposal review",
                    ),
                    "Client": lead["customer"],
                    "Nonclient": not lead["customer"],
                }
                if (
                    b["archived"]
                    or not condition[s.condition]
                    or (k == "A05" and (not b["url"] or lead["duplicate"]))
                    or (k == "A25" and not lead["customer"])
                ):
                    advance(c, x, "SKIPPED", "Record not eligible")
                    c.exec_driver_sql("update pilot set internal=0")
                    return
                if k in ("Ready", "A12", "A13", "A14") and not allowed(c, b, lead):
                    pause_for(
                        c,
                        x,
                        "Verify qualification, current package, permissions and service decisions in Lead intelligence",
                    )
                    c.exec_driver_sql("update pilot set internal=0")
                    return
                if k == "Review" and not drafts(c, x):
                    advance(c, x, "SKIPPED", "No draft to review")
                    c.exec_driver_sql("update pilot set internal=0")
                    return
                if k in ("A17", "A18") and (
                    sales.blocked(c, bid)
                    or lead.get("restricted")
                    or b["paused"]
                    or b["stage"] in sales.closed
                    or (drafts(c, x) and not allowed(c, b, lead))
                ):
                    advance(c, x, "SKIPPED", "Contact or opportunity restriction")
                    c.exec_driver_sql("update pilot set internal=0")
                    return
            if (s.approval or k in gates) and x["approval"] != fingerprint(c, x):
                pause_for(
                    c,
                    x,
                    "Confirm target and site permission"
                    if k == "A05"
                    else "Review exact inputs and confirm " + actions[k],
                )
                c.exec_driver_sql("update pilot set internal=0")
                return
            if k == "A05":
                host = (urlsplit(b["url"]).hostname or "").lower()
                wait = limits(c).cooldown - (
                    now()
                    - (one(c, "select seen from domain_limit where host=?", host) or 0)
                )
                if wait > 0:
                    c.exec_driver_sql(
                        "update checkpoint set state='RETRY_SCHEDULED' where id=?",
                        (x["id"],),
                    )
                    state(c, r, "RETRY_SCHEDULED", "Domain cooldown", x["id"], wait)
                    c.exec_driver_sql("update pilot set internal=0")
                    return
                c.exec_driver_sql(
                    "insert or replace into domain_limit values(?,unixepoch())", (host,)
                )
                aid = execution.create(c, b)
                c.exec_driver_sql(
                    "update checkpoint set audit=? where id=?", (aid, x["id"])
                )
            c.exec_driver_sql(
                "update checkpoint set attempts=attempts+1 where id=?", (x["id"],)
            )
            if k not in ("A05", "A28"):
                answer = run_local(c, u, x, b, s, lead)
                if (
                    now() - one(c, "select started from checkpoint where id=?", x["id"])
                    >= d.step_seconds
                ):
                    raise TimeoutError
                advance(c, x, "COMPLETED", answer)
            c.exec_driver_sql("update pilot set internal=0")
        if k not in ("A05", "A28"):
            return
        if k == "A05":
            execution.execute(aid, deadline=time.monotonic() + d.step_seconds)
        else:
            dest = backup(x)
        with engine.begin() as c:
            c.exec_driver_sql("begin immediate")
            if one(c, "select state from flight where id=?", r) != "RUNNING":
                return
            if k == "A05":
                outcome = one(c, "select state from audit where id=?", aid)
                if outcome not in ("PARTIAL", "COMPLETED"):
                    fail(
                        c,
                        {**x, "attempts": x["attempts"] + 1},
                        d,
                        "Audit failed or blocked. Inspect Intelligence.",
                        review=True,
                    )
                    return
                result = {"audit": aid, "state": outcome}
            else:
                c.exec_driver_sql(
                    "insert or ignore into snapshot_history(step,filename,bytes) values(?,?,?)",
                    (x["id"], dest.name, dest.stat().st_size),
                )
                result = {"verified": True, "bytes": dest.stat().st_size}
                if (
                    one(c, "select count(*) from snapshot_history")
                    > limits(c).retention
                ):
                    notify(
                        c,
                        "retention:" + str(x["id"]),
                        "Review backup retention. No files deleted.",
                    )
            if (
                now() - one(c, "select started from checkpoint where id=?", x["id"])
                >= d.step_seconds
            ):
                fail(
                    c,
                    x,
                    d,
                    "Time budget exceeded. Inspect saved result before proceeding.",
                    review=True,
                )
                return
            advance(c, x, "COMPLETED", result)
    except Exception as exc:
        with engine.begin() as c:
            c.exec_driver_sql("begin immediate")
            if one(c, "select state from flight where id=?", r) != "RUNNING":
                return
            x["attempts"] += 1
            c.exec_driver_sql(
                "update checkpoint set attempts=? where id=?", (x["attempts"], x["id"])
            )
            if k == "A28":
                notify(
                    c, f"backup:{r}", "Backup failed. Check free space and permissions."
                )
            if k == "A05":
                current = one(c, "select audit from checkpoint where id=?", x["id"])
                if current:
                    execution.cancel(c, current)
            retry = isinstance(exc, (OperationalError, TimeoutError, OSError))
            why = (
                "Step timeout"
                if isinstance(exc, TimeoutError)
                else "Temporary storage or worker error"
                if retry
                else "Permission or prerequisite failed"
                if isinstance(exc, HTTPException)
                else "Adapter failure. Review configuration."
            )
            fail(c, x, d, why, retry and k != "A05", k == "A05")


def control(c, r, command, user):
    run = rows(c, "select * from flight where id=?", r)
    check(run, "Unknown run", 404)
    old = run[0]["state"]
    check(old not in terminal, "Run closed", 409)
    step = rows(
        c,
        "select * from checkpoint where run=? and state in ('RUNNING','WAITING_APPROVAL')",
        r,
    )
    if command in ("Pause", "Cancel"):
        check(
            command == "Cancel" or old in ("QUEUED", "RUNNING", "RETRY_SCHEDULED"),
            "Cannot pause",
            409,
        )
        if step:
            x = step[0]
            if x["audit"]:
                execution.cancel(c, x["audit"])
            if command == "Pause":
                c.exec_driver_sql(
                    "update checkpoint set state='PENDING',approval=null where id=?",
                    (x["id"],),
                )
        state(
            c,
            r,
            "PAUSED" if command == "Pause" else "CANCELLED",
            command,
            actor=user["id"],
        )
    elif command == "Resume":
        check(old == "PAUSED", "Not paused", 409)
        state(c, r, "QUEUED", "Resumed", actor=user["id"])
    else:
        check(old == "WAITING_APPROVAL" and step, "No pending review", 409)
        x = step[0]
        if command == "Skip":
            event(c, r, "SKIPPED", "Owner skipped record", x["id"], user["id"])
            c.exec_driver_sql(
                "update checkpoint set state='SKIPPED',finished=unixepoch() where run=? and bid is ? and state in ('PENDING','WAITING_APPROVAL')",
                (r, x["bid"]),
            )
            finish(c, r)
