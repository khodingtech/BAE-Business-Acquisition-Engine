"""Bounded local measurements. Run as a fresh process using -m scripts.capital_benchmark."""

import json
import os
import platform
import secrets
import statistics
import tempfile
import time
from pathlib import Path

import psutil

from scripts.benchmark import measure


def run(root):
    file = Path(root).resolve() / "bench.db"
    os.environ["KH_DB"] = str(file)
    start = time.perf_counter()
    from fastapi.testclient import TestClient

    from automation import pilot
    from backend import capital as f
    from backend import studio
    from backend.app import app
    from backend.db import engine, migrate
    from scripts.snapshot import copy

    assert Path(engine.url.database).resolve() == file
    migrate()
    host = dict(
        os=platform.platform(),
        cpu=platform.processor(),
        logical=psutil.cpu_count(),
        ram_gib=round(psutil.virtual_memory().total / 2**30, 2),
    )
    with TestClient(app) as api:
        api.get("/setup").raise_for_status()
        host["startup_ms"] = round((time.perf_counter() - start) * 1000, 3)
        host["startup_rss_mb"] = pilot.sample()[0]
        token = (
            api.post(
                "/session",
                json=dict(agency="Synthetic", password=secrets.token_urlsafe()),
            )
            .raise_for_status()
            .json()
        )
    api = TestClient(app, headers={"Authorization": token})
    day = f.today()
    with engine.begin() as c:
        actor = studio.permission(c, 1)
        c.exec_driver_sql(
            "insert into business(name,identity) values('Synthetic','synthetic')"
        )
        c.exec_driver_sql(
            "insert into offer(bid,actor,kind,cents,status,reference) values(1,1,'Initial',10000,'Accepted','synthetic')"
        )
        c.exec_driver_sql(
            "insert into client(bid,offer,manager,start,renewal,status) values(1,1,1,'2020-01-01','2099-01-01','ACTIVE')"
        )
        f.plan(
            f.Plan(
                bid=1,
                first=day.replace(day=1),
                last=day,
                monthly=100,
                service="Fixture",
                ref="plan",
                agreement="Fixture",
            ),
            (c, actor),
        )
    invoices = []
    receipts = []
    for i in range(1000):
        start = time.perf_counter()
        with engine.begin() as c:
            doc = f.invoice(
                f.Invoice(
                    bid=1,
                    ref=f"B{i}",
                    dated=day,
                    due=day,
                    terms="Fixture",
                    items=[f.Line(label="Synthetic", unit=100)],
                ),
                (c, actor),
            )
            for action in ("Submit", "Approve", "Issue"):
                f.decision(
                    f.Decision(id=doc, action=action, evidence="Fixture"), (c, actor)
                )
        invoices.append((time.perf_counter() - start) * 1000)
        start = time.perf_counter()
        with engine.begin() as c:
            r = f.receipt(
                f.Receipt(
                    bid=1,
                    doc=doc,
                    amount=75,
                    dated=day,
                    method="EFT",
                    ref=f"P{i}",
                    evidence="Fixture",
                ),
                (c, actor),
            )
            f.decision(
                f.Decision(id=r, action="Verify", evidence="Fixture"), (c, actor)
            )
        receipts.append((time.perf_counter() - start) * 1000)
    host.update(
        invoice_through_issue_ms=round(statistics.median(invoices), 3),
        claim_verify_allocate_ms=round(statistics.median(receipts), 3),
        loaded_rss_mb=pilot.sample()[0],
    )

    def report(name, fmt="json"):
        return api.get(
            "/capital/report", params=dict(name=name, start=day, end=day, fmt=fmt)
        ).raise_for_status()

    result = report("Overview").json()["rows"][0]
    assert (
        result["invoiced"] == 10000000
        and result["outstanding"] == 2500000
        and result["receipts"] == 7500000
    )
    for name in ("Receivables", "Executive", "Profitability", "Overview"):
        host[name + "_ms"] = measure(lambda: report(name), 5)
    host["invoice_csv_ms"] = measure(lambda: report("Invoices", "csv"), 3)
    host["summary_pdf_ms"] = measure(lambda: report("Overview", "pdf"), 3)

    def recurring():
        with engine.begin() as c:
            assert len(f.automate(c, actor, "F01")["drafts"]) == 1

    host["recurring_ms"] = measure(recurring, 1)
    a = file.parent / "snapshot.db"
    b = file.parent / "restored.db"
    host["backup_ms"] = measure(lambda: copy(file, a, quiet=True), 1)
    host["restore_ms"] = measure(lambda: copy(a, b, quiet=True), 1)
    pilot.verify(b)
    with pilot.closing(pilot.sqlite3.connect(b)) as conn:
        assert conn.execute(
            "select count(*),sum(cents-paid-credited) from capital_balance where issued is not null"
        ).fetchone() == (1000, 2500000)
        assert conn.execute("select count(*) from payment").fetchone() == (1000,)
    engine.dispose()
    print(json.dumps(host, indent=2))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as root:
        run(root)
