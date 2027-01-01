"""Founder-run diagnostics. Only temporary databases may be opened for writing."""

from contextlib import closing
from datetime import datetime, timezone
import ctypes
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import sys
import tempfile
import time

import psutil


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").digest()


def inventory(path):
    with closing(
        sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    ) as db:
        db.execute("pragma trusted_schema=off")
        if (
            db.execute("pragma integrity_check").fetchall() != [("ok",)]
            or db.execute("pragma foreign_key_check").fetchone()
        ):
            raise ValueError("Integrity")
        version = db.execute("select version_num from alembic_version").fetchall()
        if version not in ([("007",)], [("008",)], [("009",)]):
            raise ValueError("Version")
        result = {}
        for (table,) in db.execute(
            "select name from sqlite_master where type='table' and name not like 'sqlite_%' and name!='alembic_version'"
        ):
            if not table.isidentifier():
                raise ValueError("Schema")
            fields = [
                r[1]
                for r in db.execute(f'pragma table_info("{table}")')
                if (table, r[1]) != ("lead_snapshot", "checked")
            ]
            if not fields or not all(x.isidentifier() for x in fields):
                raise ValueError("Columns")
            names = ",".join('"' + x + '"' for x in fields)
            h = hashlib.sha256()
            for row in db.execute(f'SELECT {names} FROM "{table}" ORDER BY rowid'):
                h.update(repr(row).encode("utf8"))
                h.update(b"\n")
            result[table] = (fields, h.digest())
        if (
            not {"business", "document", "payment", "employee", "flow", "owner"}
            <= result.keys()
        ):
            raise ValueError("Incomplete schema")
        return version[0][0], result


def rehearse(source, copy_path):
    if (
        not source.is_file()
        or source.is_symlink()
        or any(
            Path(str(source) + suffix).exists()
            for suffix in ("-wal", "-shm", "-journal")
        )
    ):
        raise ValueError("Provide a closed verified backup")
    if copy_path.exists():
        raise FileExistsError("Destination must be new")
    before = digest(source)
    with source.open("rb") as src, copy_path.open("xb") as dst:
        shutil.copyfileobj(src, dst)
    if digest(copy_path) != before:
        raise ValueError("Copy changed")
    revision, original = inventory(copy_path)
    from backend.db import engine, migrate

    if Path(engine.url.database).resolve() != copy_path.resolve():
        raise RuntimeError("Expected isolated migration target")
    try:
        migrate()
        with engine.connect() as c:
            if c.exec_driver_sql("pragma wal_checkpoint(truncate)").first()[0]:
                raise RuntimeError("Checkpoint")
    finally:
        engine.dispose()
    head, after = inventory(copy_path)
    if (
        head != "009"
        or any(after.get(k) != v for k, v in original.items())
        or digest(source) != before
    ):
        raise ValueError("Record mismatch")
    return {
        "source_revision": revision,
        "target_revision": head,
        "existing_rows_preserved": True,
        "backup_unchanged": True,
    }


def disconnected():
    active = psutil.net_if_stats()
    return not any(
        active.get(name)
        and active[name].isup
        and any(
            a.family in (2, 23)
            and not a.address.startswith("127.")
            and a.address != "::1"
            for a in addresses
        )
        for name, addresses in psutil.net_if_addrs().items()
    )


def probe(port):
    from playwright.sync_api import sync_playwright
    from intelligence.mobile import edge_path
    from pypdf import PdfReader
    from io import BytesIO

    base = f"http://127.0.0.1:{port}"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=edge_path(),
            chromium_sandbox=True,
            args=["--disable-background-networking"],
        )
        try:
            page = browser.new_page(service_workers="block")
            page.route(
                "**/*",
                lambda route: (
                    route.continue_()
                    if route.request.url.startswith(base + "/")
                    else route.abort()
                ),
            )
            page.goto(base)
            page.get_by_role("button", name="Create local account").wait_for(
                timeout=20000
            )

            def post(path, data):
                response = page.request.post(base + path, data=data, headers=headers)
                if not response.ok:
                    raise RuntimeError("Local request failed")
                return response.json()

            headers = {}
            headers["Authorization"] = post(
                "/session", dict(agency="Synthetic", password=secrets.token_urlsafe())
            )
            post("/api/import", dict(text="name,location\nSynthetic,Test", save=True))
            post(
                "/api/crm/1", dict(stage="Qualified", contact="", note="Synthetic only")
            )
            n = post(
                "/api/document/1",
                dict(kind="Proposal", amount="12.34", body="Local verification"),
            )
            payload = page.request.get(base + f"/api/pdf/{n}", headers=headers).body()
            if (
                "12.34"
                not in PdfReader(BytesIO(payload), strict=True).pages[0].extract_text()
            ):
                raise RuntimeError("Proposal export")
        finally:
            browser.close()


def device():
    import winreg

    def read(name):
        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\BIOS"
            ) as bios:
                return str(winreg.QueryValueEx(bios, name)[0]).lower()
        except OSError:
            return ""

    make = read("SystemManufacturer")
    family = read("SystemFamily") + " " + read("SystemProductName")
    version = sys.getwindowsversion()
    return {
        "windows_11_client": version.product_type == 1
        and version.build >= 22000
        and version.major == 10,
        "build": version.build,
        "lenovo": make.lower() == "lenovo",
        "ideapad_3": "ideapad 3" in family.lower(),
        "ram_gib": round(psutil.virtual_memory().total / 2**30, 1),
    }


def run(mode, serve, quiet):
    os.chdir(sys._MEIPASS)
    os.environ.pop("PLAYWRIGHT_NODEJS_PATH", None)
    root = Path(os.environ["LOCALAPPDATA"]) / "Khoding Technologies" / "BAE Review"
    root.mkdir(parents=True, exist_ok=True)
    report = {
        "version": "0.9.2-rc.2",
        "check": mode,
        "utc": datetime.now(timezone.utc).isoformat(),
        "production_approval": False,
    }
    started = time.monotonic()
    message = "Check failed. For migration use a verified closed BAE backup named backup.db in the review folder."
    try:
        with tempfile.TemporaryDirectory(dir=root) as folder:
            path = Path(folder) / "trial.db"
            os.environ["KH_DB"] = str(path)
            if mode == "migration":
                report.update(rehearse(root / "backup.db", path))
                message = "Trial migration passed. Original backup unchanged. No cutover performed."
            else:
                report.update(device())
                before = disconnected()
                from backend.db import migrate

                migrate()
                serve(Path(folder), probe)
                from scripts.snapshot import copy

                copy(path, Path(folder) / "restore.db", quiet=True)
                offline = before and disconnected()
                report.update(
                    no_active_network_at_endpoints=offline, local_ui_crm_pdf_backup=True
                )
                message = "Local tests passed. " + (
                    "No active network detected at start and finish."
                    if offline
                    else "Offline status unconfirmed. Disconnect all networks and repeat."
                )
        report["passed_local_checks"] = True
    except Exception as exc:
        if quiet:
            raise
        report.update(passed_local_checks=False, error=type(exc).__name__)
        if mode != "migration":
            message = (
                "Local test failed. Check Edge, disk space and Windows permissions."
            )
    report["seconds"] = round(time.monotonic() - started, 2)
    receipt = root / (mode + ".json")
    receipt.write_text(json.dumps(report, indent=2), encoding="utf8")
    if not quiet:
        ctypes.windll.user32.MessageBoxW(
            None,
            message + "\n\nReport saved to " + str(receipt),
            "BAE local verification",
            64 if report["passed_local_checks"] else 16,
        )
    return 0 if report["passed_local_checks"] else 1
