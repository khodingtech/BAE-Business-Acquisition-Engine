"""Fresh process only. Run with python -m scripts.stability."""

import tempfile, time, shutil, statistics
from pathlib import Path
import psutil
from scripts.capital_benchmark import run


def sample(folder):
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
    readings = []
    day = str(today())
    with TestClient(app):
        start = time.monotonic()
        proc.cpu_percent()
        while time.monotonic() - start < 120:
            t = time.monotonic()
            with engine.connect() as c:
                data = executive(c, day, day)
                assert data["outstanding"] == 2500000
                count = pilot.one(
                    c, "select count(*) from flight where state='COMPLETED'"
                )
            readings.append(((time.monotonic() - t) * 1000, pilot.sample()[0], count))
            time.sleep(1)
        print(
            dict(
                seconds=round(time.monotonic() - start, 2),
                polls=len(readings),
                completed=count,
                median_ms=statistics.median(x[0] for x in readings),
                rss_range=[min(x[1] for x in readings), max(x[1] for x in readings)],
                cpu_pct=proc.cpu_percent(),
                chromium_process_sum_mib=chromium,
                initial_bytes=before,
                final_bytes=disk(),
            )
        )
        assert count == 100
    engine.dispose()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        sample(folder)
