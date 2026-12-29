"""Run as a fresh process. No live targets, operational database or external writes."""

import json
import os
import platform
import secrets
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import psutil

from scripts.benchmark import measure


def main(root):
    os.environ["KH_DB"] = str(Path(root) / "bench.db")
    start = time.perf_counter()
    from fastapi.testclient import TestClient

    from automation import pilot as p
    from automation import worker
    from automation.definitions import Definition, template
    from backend.app import app
    from backend.db import engine, migrate, rows

    assert Path(engine.url.database).resolve() == Path(os.environ["KH_DB"]).resolve()
    migrate()
    proc = psutil.Process()
    stats = dict(
        host=platform.platform(),
        cpu=platform.processor(),
        logical=psutil.cpu_count(),
        ram_gib=round(psutil.virtual_memory().total / 2**30, 2),
    )
    with TestClient(app) as server:
        server.get("/setup").raise_for_status()
        stats["import_migrate_start_inprocess_ms"] = round(
            (time.perf_counter() - start) * 1000, 2
        )
        stats["rss_mb"] = p.sample()[0]
        stats["idle_cpu_pct"] = proc.cpu_percent(4)
        stats["idle_rss_mb"] = p.sample()[0]
    client = TestClient(app)

    def send(path, **kw):
        return client.post("/" + path, json=kw).raise_for_status().json()

    client.headers["Authorization"] = send(
        "session", agency="Synthetic only", password=secrets.token_urlsafe()
    )
    for a in range(10):
        send(
            "api/import",
            text=json.dumps([dict(name=f"Synthetic {a}-{b}") for b in range(100)]),
            save=True,
        )
    with engine.connect() as c:
        assert p.one(c, "select count(*) from business") == 1000
    data = template("Master").model_dump_json()
    stats["validation_ms"] = measure(lambda: Definition.model_validate_json(data), 100)
    flows = []
    for code in ("A03", "A08", "A28"):
        f = send(
            "pilot/save",
            definition=template(code).model_dump(mode="json") | dict(limit=1),
        )
        send("pilot/activate", id=f, active=True)
        with engine.connect() as c:
            flows.append(rows(c, "select * from flow where id=?", f)[0])

    def submit(i):
        with engine.begin() as c:
            return p.enqueue(c, flows[i % 2], str(i), i + 1)

    seq = iter(range(100))
    stats["enqueue_commit_ms"] = measure(lambda: submit(next(seq)), 100)
    stats["dashboard_ms"] = measure(
        lambda: client.get("/pilot/dashboard").raise_for_status(), 8
    )
    with engine.begin() as c:
        assert p.one(c, "select count(*) from flight where state='QUEUED'") == 100
        c.exec_driver_sql("update job set state='RUNNING' where id=1")
        p.claim(c, 1)
    stats["restart_recovery_ms"] = measure(worker.recover, 1)
    with patch.object(p, "run_local", side_effect=TimeoutError):
        worker.tick()
    with engine.begin() as c:
        assert (
            p.one(c, "select count(*) from flight where state='RETRY_SCHEDULED'") == 1
        )
        c.exec_driver_sql("update job set due=0 where kind='Workflow'")
    t = time.perf_counter()
    stats["tick_median_ms"] = measure(worker.tick, 100)
    stats["direct_ticks_per_second"] = round(100 / (time.perf_counter() - t), 2)
    with engine.connect() as c:
        assert p.one(c, "select count(*) from flight where state='COMPLETED'") == 100

    def persist():
        with engine.begin() as c:
            c.exec_driver_sql(
                "update checkpoint set result=json_set(result,'$.probe',?) where id=1",
                (time.perf_counter_ns(),),
            )
            p.event(c, 1, "BENCHMARK", "Persistence probe")

    stats["checkpoint_and_event_commit_ms"] = measure(persist, 20)
    with engine.begin() as c:
        p.enqueue(c, flows[2], "backup")
    stats["backup_tick_ms"] = measure(worker.tick, 1)
    with engine.connect() as c:
        assert p.one(c, "select count(*) from snapshot_history") == 1
    with TestClient(app):
        i = send("pilot/run", id=1, key="latency-test")
        start = time.perf_counter()
        for _ in range(200):
            with engine.connect() as c:
                if p.one(c, "select state from flight where id=?", i) == "COMPLETED":
                    break
            time.sleep(0.025)
        else:
            raise TimeoutError
        stats["scheduled_dispatch_to_completion_ms"] = round(
            (time.perf_counter() - start) * 1000, 2
        )
    engine.dispose()
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        main(folder)
