"""Fresh process only. Run with python -m scripts.stability."""

import tempfile, time, shutil, statistics
from pathlib import Path
import psutil
from scripts.capital_benchmark import run


def sample(folder, seconds=120):
    run(folder)
    from backend.app import app
    from backend.db import engine, rows
    from automation import pilot
    from automation.definitions import template
    from backend.autopilot import save, Save
    from backend.studio import permission
    from backend.capital import executive, today
    from fastapi.testclient import TestClient
    from playwright.sync_api import sync_playwright

    assert Path(engine.url.database).resolve() == Path(folder).resolve() / "bench.db"

    def disk():
        return sum(p.stat().st_size for p in Path(folder).glob("bench.db*"))

    before = disk()
    with engine.begin() as c:
        c.exec_driver_sql(
            "insert into business(name,identity) values(?,?)",
            [(f"Synthetic {i}", str(i)) for i in range(999)],
        )
        assert pilot.one(c, "select count(*) from business") == 1000
        actor = permission(c, 1)
        fid = save(Save(definition=template("A30")), (c, actor))
        c.exec_driver_sql("update flow set active=1 where id=?", (fid,))
        f = rows(c, "select * from flow where id=?", fid)[0]
        for n in range(100):
            pilot.enqueue(c, f, str(n))
    proc = psutil.Process()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_content("<main>Offline QA</main>")
        chromium = (
            sum(
                p.memory_info().rss
                for p in proc.children(recursive=True)
                if p.is_running() and "chrom" in p.name().lower()
            )
            // 2**20
        )
        browser.close()
    assert not any("chrom" in p.name().lower() for p in proc.children(recursive=True))
    readings = []
    expected = 100
    next_batch = 180
    day = str(today())
    with TestClient(app):
        start = time.monotonic()
        proc.cpu_percent()
        while time.monotonic() - start < seconds:
            t = time.monotonic()
            if t - start >= next_batch and seconds - next_batch > 45:
                with engine.begin() as c:
                    for i in range(expected, expected + 10):
                        pilot.enqueue(c, f, str(i))
                expected += 10
                next_batch += 180
            with engine.connect() as c:
                data = executive(c, day, day)
                assert data["outstanding"] == 2500000
                count = pilot.one(
                    c, "select count(*) from flight where state='COMPLETED'"
                )
            readings.append(((time.monotonic() - t) * 1000, pilot.sample()[0], count))
            if len(readings) % 180 == 0:
                print(
                    round(t - start),
                    count,
                    expected,
                    readings[-1][1],
                    disk(),
                    flush=True,
                )
            time.sleep(1)
        print(
            dict(
                seconds=round(time.monotonic() - start, 2),
                polls=len(readings),
                completed=count,
                peak_ms=max(x[0] for x in readings),
                first_last_rss=[readings[0][1], readings[-1][1]],
                median_ms=statistics.median(x[0] for x in readings),
                rss_range=[min(x[1] for x in readings), max(x[1] for x in readings)],
                cpu_pct=proc.cpu_percent(),
                chromium_process_sum_mib=chromium,
                initial_bytes=before,
                final_bytes=disk(),
            )
        )
        assert count == expected
        with engine.connect() as c:
            assert pilot.one(c, "select count(distinct origin) from flight") == expected
            assert pilot.one(c, "select count(*) from flight") == expected
            assert (
                pilot.one(
                    c, "select count(*) from notice where key like '%:COMPLETED:%'"
                )
                == expected
            )
            assert not pilot.one(
                c,
                "select count(*) from flight f where not exists(select 1 from notice where key like f.id || ':COMPLETED:%')",
            )
    from scripts.snapshot import copy
    import sqlite3
    from contextlib import closing

    backup = Path(folder) / "final.db"
    restored = Path(folder) / "restore-final.db"
    copy(engine.url.database, backup)
    copy(backup, restored)
    with closing(sqlite3.connect(restored)) as db:
        assert (
            db.execute(
                "select count(*) from flight where state='COMPLETED'"
            ).fetchone()[0]
            == expected
        )
        print("Restored all completed jobs and verified notifications")
    engine.dispose()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        import argparse

        parser = argparse.ArgumentParser()
        parser.add_argument("--minutes", type=int, choices=range(2, 61), default=2)
        sample(folder, parser.parse_args().minutes * 60)
