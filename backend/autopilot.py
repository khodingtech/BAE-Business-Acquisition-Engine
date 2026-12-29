"""Owner-only management plane. Imported definitions never grant execution rights."""

import json
from typing import Literal

from fastapi import APIRouter, Query
from pydantic import Field

from automation import pilot as p
from automation.definitions import (
    Definition,
    Limits,
    actions,
    events,
    gates,
    global_actions,
    template,
)
from backend.db import rows
from backend.team import Session, access, audit, check
from intelligence.commercial import ID, Input, last

router = APIRouter(prefix="/pilot")


def owner(session):
    return access(session, owner=True)


def flow(c, i):
    f = rows(c, "select * from flow where id=?", i)
    check(f, "Unknown workflow", 404)
    return f[0]


@router.get("/library")
def library(session: Session):
    c, u = owner(session)
    return dict(
        actions=actions,
        triggers=events,
        gates=sorted(gates),
        templates={
            a: template(a)
            for a in ["Master", *actions.keys()]
            if a not in ("Ready", "Review")
        },
        flows=rows(
            c,
            "select f.*,r.data from flow f join revision r on r.flow=f.id and r.version=f.version order by f.id desc",
        ),
    )


@router.get("/versions")
def versions(session: Session, id: int = Query(gt=0, lt=2**63)):
    c, u = owner(session)
    return rows(c, "select * from revision where flow=? order by version desc", id)


class Save(Input):
    definition: Definition
    id: ID | None = None
    version: ID | None = None


@router.post("/save")
def save(d: Save, session: Session):
    c, u = owner(session)
    if d.id:
        f = flow(c, d.id)
        check(f["version"] == d.version, "Refresh workflow first", 409)
        check(
            not p.one(
                c, "select id from flight where flow=? and finished is null", d.id
            ),
            "Finish or cancel open runs first",
            409,
        )
        i = d.id
        v = f["version"] + 1
        c.exec_driver_sql(
            "update flow set active=0,version=?,trigger=?,next=null where id=?",
            (v, d.definition.trigger, i),
        )
    else:
        i = c.exec_driver_sql(
            "insert into flow(version,active,trigger,actor) values(1,0,?,?)",
            (d.definition.trigger, u["id"]),
        ).lastrowid
        v = 1
    c.exec_driver_sql(
        "insert into revision values(?,?,?,unixepoch())",
        (i, v, d.definition.model_dump_json()),
    )
    audit(c, u, "Workflow saved", workflow=i, version=v)
    return i


class Activate(Input):
    id: ID
    active: bool


@router.post("/activate")
def activate(d: Activate, session: Session):
    c, u = owner(session)
    f = flow(c, d.id)
    cfg = p.definition(c, d.id, f["version"])
    due = f["next"]
    if cfg.trigger == "Schedule" and not due and d.active:
        due = cfg.stamp(cfg.start)
    c.exec_driver_sql(
        "update flow set active=?,next=? where id=?", (d.active, due, d.id)
    )
    if not d.active:
        for r in rows(
            c,
            "select id from flight where flow=? and state in ('QUEUED','RUNNING','RETRY_SCHEDULED')",
            d.id,
        ):
            p.control(c, r["id"], "Pause", u)
    audit(c, u, "Workflow activation", workflow=d.id, active=d.active)


@router.post("/plan")
def plan(d: Definition, session: Session):
    c, u = owner(session)
    records = []
    for i in p.targets(c, d):
        if i:
            b = p.sales.business(c, u, i)
            lead = last(c, "lead_snapshot", i)
            records.append(
                dict(
                    id=i,
                    name=b["name"],
                    url=b["url"],
                    state=lead.get("state", "Unassessed"),
                    eligible=bool(p.allowed(c, b, lead)),
                )
            )
    return dict(
        records=records,
        definition=d,
        system=d.steps[0].action in global_actions,
        steps=[
            dict(
                action=s.action,
                label=actions[s.action],
                approval=s.approval or s.action in gates,
                condition=s.condition,
                after=s.after,
            )
            for s in d.steps
        ],
        requirements="Website permission for each URL. Current accepted services, package, qualification and consent for acquisition drafts. Studio approval remains separate.",
    )


class Launch(Input):
    id: ID
    key: str = Field(pattern=r"^[A-Za-z0-9_-]{8,80}$")


@router.post("/run")
def launch(d: Launch, session: Session):
    c, u = owner(session)
    return p.enqueue(c, flow(c, d.id), "manual:" + d.key)


@router.get("/dashboard")
def dashboard(
    session: Session,
    offset: int = Query(default=0, ge=0, le=10000000),
    status: str = "",
):
    c, u = owner(session)
    return dict(
        mode=p.one(c, "select mode from pilot"),
        limits=p.limits(c),
        metrics=rows(
            c,
            """select (select count(*) from flow where active) active,(select count(*) from flow where active and next is not null) scheduled,(select count(*) from job where state='RUNNING') running,(select count(*) from job where state='PENDING') queued,count(*) filter(where state='COMPLETED') completed,count(*) filter(where state='FAILED') failed,count(*) filter(where state='COMPLETED_WITH_ERRORS') partial,count(*) filter(where state='WAITING_APPROVAL') approvals,round(avg(finished-started),1) average_seconds,(select count(*) from flight_event where state='RETRY_SCHEDULED') retries from flight""",
        )[0],
        resources=p.sample(),
        runs=rows(
            c,
            """select t.*,j.due,j.note,json_extract(v.data,'$.name') name,(select count(*) from checkpoint where run=t.id and state='FAILED') failed,(select count(*) from checkpoint where run=t.id and state='SKIPPED') skipped,(select count(*) from checkpoint where run=t.id) total,(select count(*) from checkpoint where run=t.id and state in ('COMPLETED','FAILED','SKIPPED','CANCELLED')) done from flight t join job j on j.id=t.id join revision v on v.flow=t.flow and v.version=t.version where (?='' or t.state=?) order by t.id desc limit 40 offset ?""",
            status,
            status,
            offset,
        ),
        notices=rows(
            c,
            "select * from notice where status!='Dismissed' order by id desc limit 50",
        ),
        backups=rows(
            c, "select * from snapshot_history order by created desc,step desc limit 30"
        ),
        jobs=rows(
            c,
            "select id,kind,state,due,attempts from job where state in ('PENDING','RUNNING','FAILED') order by due limit 50",
        ),
    )


@router.get("/detail")
def detail(session: Session, id: int = Query(gt=0, lt=2**63)):
    c, u = owner(session)
    r = rows(c, "select * from flight where id=?", id)
    check(r, "Unknown run", 404)
    steps = rows(c, "select * from checkpoint where run=? order by id", id)
    for x in steps:
        if x["state"] == "WAITING_APPROVAL":
            x["token"] = p.fingerprint(c, x)
            x["documents"] = rows(
                c,
                "select s.doc,s.version,s.state from studio s where doc in (select value from json_each(?))",
                json.dumps(p.drafts(c, x)),
            )
            if x["bid"]:
                b = p.sales.business(c, u, x["bid"])
                lead = last(c, "lead_snapshot", x["bid"])
                x["inputs"] = dict(
                    name=b["name"],
                    url=b["url"],
                    stage=b["stage"],
                    qualification=lead.get("state"),
                    estimate_cents=lead.get("value"),
                    permitted=p.sales.permitted(c, x["bid"]),
                )
    return dict(
        run=r[0],
        steps=steps,
        history=rows(
            c, "select * from flight_event where run=? order by id desc limit 200", id
        ),
        records=rows(
            c,
            "select bid,count(*) steps,sum(state='COMPLETED') completed,sum(state='FAILED') failed,sum(state='SKIPPED') skipped from checkpoint where run=? group by bid",
            id,
        ),
    )


class Command(Input):
    id: ID
    command: Literal["Pause", "Cancel", "Resume", "Approve", "Skip", "Retry"]
    token: str = ""
    reason: str = Field(default="", max_length=400)


@router.post("/control")
def control(d: Command, session: Session):
    c, u = owner(session)
    if d.command in ("Pause", "Cancel", "Skip"):
        p.control(c, d.id, d.command, u)
        return
    r = rows(
        c,
        "select t.*,f.active from flight t join flow f on f.id=t.flow and f.version=t.version where t.id=?",
        d.id,
    )
    check(
        r and r[0]["active"] and p.one(c, "select mode from pilot") == "Active",
        "Activate this version and resume global dispatch",
        409,
    )
    r = r[0]
    if d.command == "Resume":
        p.control(c, d.id, "Resume", u)
        return
    if d.command == "Retry":
        check(
            r["state"] in ("FAILED", "COMPLETED_WITH_ERRORS") and d.reason,
            "Only failed runs can retry with a reason",
            409,
        )
        check(
            p.capacity(c)
            and not p.one(
                c,
                "select id from flight_event where run=? and state='MANUAL_RETRY'",
                d.id,
            ),
            "Retry already used or capacity reached",
            409,
        )
        first = p.one(
            c, "select min(id) from checkpoint where run=? and state='FAILED'", d.id
        )
        check(first, "No failed step to retry", 409)
        c.exec_driver_sql(
            "update flight set state='PENDING',finished=null,started=null where id=?",
            (d.id,),
        )
        c.exec_driver_sql(
            "update checkpoint set state='PENDING',finished=null,approval=null where run=? and id>=? and state in ('FAILED','CANCELLED','SKIPPED')",
            (d.id, first),
        )
        p.event(c, d.id, "MANUAL_RETRY", d.reason, actor=1)
        p.state(c, d.id, "QUEUED", "Owner retry", actor=1)
        return
    xs = rows(
        c, "select * from checkpoint where run=? and state='WAITING_APPROVAL'", d.id
    )
    check(
        r["state"] == "WAITING_APPROVAL" and xs and d.reason,
        "Review and document approval first",
        409,
    )
    x = xs[0]
    check(d.token == p.fingerprint(c, x), "Inputs changed. Refresh and review.", 409)
    if x["action"] == "A05":
        check(
            d.reason and p.one(c, "select url from business where id=?", x["bid"]),
            "Confirm URL permission",
            400,
        )
    c.exec_driver_sql(
        "update checkpoint set approval=?,state='PENDING' where id=?",
        (d.token, x["id"]),
    )
    p.event(c, d.id, "APPROVED", d.reason + " · " + d.token, x["id"], 1)
    p.state(c, d.id, "QUEUED", "Approved checkpoint", x["id"], actor=1)


class Settings(Input):
    mode: Literal["Active", "Paused", "Stopped"]
    limits: Limits


@router.post("/settings")
def settings(d: Settings, session: Session):
    c, u = owner(session)
    c.exec_driver_sql(
        "update pilot set mode=?,limits=?", (d.mode, d.limits.model_dump_json())
    )
    if d.mode == "Stopped":
        for r in rows(c, "select id from flight where finished is null"):
            p.control(c, r["id"], "Cancel", u)
        for a in rows(c, "select id from audit where state='RUNNING'"):
            p.execution.cancel(c, a["id"])
        c.exec_driver_sql("update job set state='CANCELLED' where state='RUNNING'")
    audit(c, u, "Automation settings", mode=d.mode, limits=d.limits.model_dump())


class Notice(Input):
    id: ID
    status: Literal["Read", "Unread", "Acknowledged", "Dismissed"]


@router.post("/notice")
def notice(d: Notice, session: Session):
    c, u = owner(session)
    check(
        c.exec_driver_sql(
            "update notice set status=? where id=?", (d.status, d.id)
        ).rowcount,
        "Unknown notice",
        404,
    )


class Verify(Input):
    step: ID


@router.post("/verify")
def verify(d: Verify, session: Session):
    c, u = owner(session)
    name = p.one(c, "select filename from snapshot_history where step=?", d.step)
    check(
        name
        and name
        == f"verified-{d.step}-{p.one(c, 'select backup_key from checkpoint where id=?', d.step)}.db",
        "Unknown snapshot",
        404,
    )
    try:
        p.verify(p.directory() / name)
    except (OSError, p.sqlite3.Error):
        check(False, "Snapshot verification failed", 409)
    audit(c, u, "Backup verified", step=d.step)
    return True
