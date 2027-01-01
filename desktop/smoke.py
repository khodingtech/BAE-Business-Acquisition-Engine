"""Synthetic black-box tests. Run only on a disposable Windows runner."""

from contextlib import closing
import ctypes as ct
from ctypes import wintypes as w
from datetime import datetime
import json, os, platform, secrets, shutil, socket, sqlite3, subprocess, sys, tempfile, time, zipfile
from pathlib import Path
from zoneinfo import ZoneInfo
import httpx
import psutil
from playwright.sync_api import sync_playwright

assert os.getenv("GITHUB_ACTIONS") == "true" and sys.platform == "win32"
dist = Path("dist").resolve()
work = Path(tempfile.mkdtemp(prefix="BAE Málaga "))
app = work / "Installed Edition"
env = {
    k: v
    for k, v in os.environ.items()
    if k.upper()
    in {
        "COMSPEC",
        "PATHEXT",
        "SYSTEMROOT",
        "WINDIR",
        "TEMP",
        "TMP",
        "USERPROFILE",
        "HOMEDRIVE",
        "HOMEPATH",
        "PROGRAMFILES",
        "PROGRAMFILES(X86)",
        "PROGRAMW6432",
        "COMMONPROGRAMFILES",
        "COMMONPROGRAMFILES(X86)",
        "PROGRAMDATA",
        "APPDATA",
        "USERNAME",
        "OS",
        "PROCESSOR_ARCHITECTURE",
        "NUMBER_OF_PROCESSORS",
        "SYSTEMDRIVE",
    }
}
env.update(
    LOCALAPPDATA=str(work / "Private"), PATH=os.environ["SystemRoot"] + "\\System32"
)
root = Path(env["LOCALAPPDATA"]) / "Khoding Technologies" / "BAE"
root.mkdir(parents=True)
log = root / "desktop.log"
db = root / "local.db"
exe = app / "BAE.exe"
setup = work / "BAE-Setup.exe"
shutil.copyfile(dist / setup.name, setup)
pwd = secrets.token_urlsafe()
day = str(datetime.now(ZoneInfo("Africa/Johannesburg")).date())
user = ct.windll.user32
ct.windll.kernel32.SetErrorMode(3)
stats = {
    "host": platform.platform(),
    "installer": setup.stat().st_size,
    "portable": (dist / "BAE-Portable.zip").stat().st_size,
}


def command(*args, **kw):
    # NSIS /D= and _?= must be last and unquoted even with spaces.
    line = (
        (subprocess.list2cmdline(args[:-1]) + " " + args[-1])
        if args[-1].startswith(("/D=", "_?="))
        else args
    )
    result = subprocess.run(
        line, cwd=work, env=env, timeout=180, capture_output=True, **kw
    )
    print(Path(args[0]).name, "exit", result.returncode, flush=True)
    assert result.returncode == 0, result.stderr[:300]
    return result.stdout


def windows(pids, close=False):
    titles = []

    @ct.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def visit(hwnd, _):
        pid = w.DWORD()
        user.GetWindowThreadProcessId(hwnd, ct.byref(pid))
        if pid.value in pids and user.IsWindowVisible(hwnd):
            title = ct.create_unicode_buffer(256)
            user.GetWindowTextW(hwnd, title, 256)
            titles.append(title.value)
            if close:
                user.PostMessageW(hwnd, 16, 0, 0)
        return True

    user.EnumWindows(visit, 0)
    return titles


def launch(binary):
    global proc, api
    before = log.stat().st_size if log.exists() else 0
    t = time.monotonic()
    proc = subprocess.Popen([binary], cwd=work, env=env)
    for _ in range(450):
        if proc.poll() is not None:
            raise RuntimeError(f"Launcher exited {proc.returncode}")
        if log.exists():
            lines = log.read_bytes()[before:].decode()
            if "Ready on loopback port " in lines:
                port = int(lines.split("Ready on loopback port ")[-1].split()[0])
                break
        time.sleep(0.2)
    else:
        raise RuntimeError("Startup failed " + str(windows([proc.pid])))
    api = httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=15)
    assert (
        api.get("/").status_code == 200 and api.get("/api/overview").status_code == 401
    )
    assert all(
        x.laddr.ip == "127.0.0.1"
        for x in psutil.Process(proc.pid).net_connections("tcp")
        if x.status == "LISTEN"
    )
    print("Backend ready", round(time.monotonic() - t, 2), flush=True)
    for _ in range(150):
        if any(
            "Business Acquisition Engine" in title
            for title in windows(
                [x.pid for x in psutil.Process(proc.pid).children(recursive=True)]
            )
        ):
            break
        time.sleep(0.2)
    else:
        raise RuntimeError("No rendered app window")
    stats.setdefault("cold_window_s", round(time.monotonic() - t, 2))
    return port


def stop():
    children = psutil.Process(proc.pid).children(recursive=True)
    windows([x.pid for x in children], True)
    print("Window close exit", proc.wait(35), flush=True)
    assert proc.returncode == 0
    assert not psutil.wait_procs(children, 10)[1]
    api.close()


def post(url, **kw):
    r = api.post(url, json=kw)
    assert r.is_success, (url, r.status_code, r.text[:120])
    return r.json()


def login(first=False):
    assert api.get("/setup").json() == first
    api.headers["Authorization"] = post("/session", agency="Synthetic", password=pwd)
    if not first:
        assert api.get("/api/business/1").json()["stage"] == "Qualified"
        reconcile()


def reconcile():
    t = time.monotonic()
    r = (
        api.get("/capital/report", params=dict(name="Overview", start=day, end=day))
        .raise_for_status()
        .json()["rows"][0]
    )
    stats.setdefault("report_ms", round((time.monotonic() - t) * 1000, 2))
    assert (r["invoiced"], r["receipts"], r["outstanding"]) == (1234, 1234, 0)
    print("ZAR 12.34 verified. Difference 0.00")


def workflow(code):
    definition = api.get("/pilot/library").json()["templates"][code]
    fid = post("/pilot/save", definition=definition)
    post("/pilot/activate", id=fid, active=True)
    t = time.monotonic()
    i = post("/pilot/run", id=fid, key="synthetic")
    for _ in range(90):
        state = api.get(f"/pilot/detail?id={i}").json()["run"]["state"]
        if state == "COMPLETED":
            break
        time.sleep(0.3)
    assert state == "COMPLETED", state
    stats[code + "_seconds"] = round(time.monotonic() - t, 2)


def upgrade_wizard():
    # Exercise the real wizard using its standard Next/Install/Finish controls.
    wizard = subprocess.Popen([setup], cwd=work, env=env)
    controls = []
    user.GetDlgItem.restype = w.HWND

    @ct.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def advance(hwnd, _):
        owner = w.DWORD()
        user.GetWindowThreadProcessId(hwnd, ct.byref(owner))
        if owner.value != wizard.pid or not user.IsWindowVisible(hwnd):
            return True
        button = user.GetDlgItem(hwnd, 1)
        if button and user.IsWindowEnabled(button) and user.IsWindowVisible(button):
            label = ct.create_unicode_buffer(80)
            user.GetWindowTextW(button, label, 80)
            word = label.value.replace("&", "").split()
            if word and word[0] in ("Next", "Install", "Finish"):
                controls.append(word[0])
                user.PostMessageW(button, 0x00F5, 0, 0)
        return True

    end = time.monotonic() + 120
    while wizard.poll() is None and time.monotonic() < end:
        user.EnumWindows(advance, 0)
        time.sleep(0.5)
    print("Wizard", controls[:8], "exit", wizard.poll(), flush=True)
    assert wizard.poll() == 0 and {"Next", "Install", "Finish"}.issubset(controls)


def install(upgrade=False):
    if upgrade:
        upgrade_wizard()
    else:
        command(setup, "/S", "/D=" + str(app))
    assert exe.is_file() and (app / "Uninstall.exe").is_file()
    import hashlib

    for f in (dist / "BAE").rglob("*"):
        if f.is_file():
            installed = app / f.relative_to(dist / "BAE")
            assert (
                hashlib.sha256(f.read_bytes()).digest()
                == hashlib.sha256(installed.read_bytes()).digest()
            ), f.name
    import winreg

    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\Uninstall\KhodingBAE",
    ) as entry:
        assert winreg.QueryValueEx(entry, "DisplayIcon")[0].lower() == str(exe).lower()
    print("All installed bytes match")
    print("Installed", flush=True)


def test():
    install()
    stats["installed"] = sum(p.stat().st_size for p in app.rglob("*") if p.is_file())
    with socket.socket() as occupied:
        occupied.bind(("127.0.0.1", 0))
        occupied.listen()
        assert launch(exe) != occupied.getsockname()[1]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")
        page = browser.new_page()
        page.goto(str(api.base_url))
        page.get_by_text("Create local account", exact=True).wait_for()
        browser.close()
    duplicate = subprocess.Popen([exe], cwd=work, env=env)
    for _ in range(100):
        if windows([duplicate.pid], True):
            break
        time.sleep(0.2)
    assert duplicate.wait(10) == 1 and proc.poll() is None
    assert "failure RuntimeError" in log.read_text()
    print("Second instance rejected")
    login(True)
    post("/api/import", text="name,location\nSynthetic,Test Town", save=True)
    post("/api/crm/1", stage="Qualified", contact="", note="Synthetic only")
    n = post(
        "/api/document/1", kind="Proposal", amount="12.34", body="Synthetic fixture"
    )
    assert api.get("/api/pdf/" + str(n)).content.startswith(b"%PDF")
    doc = post(
        "/capital/invoice",
        bid=1,
        ref="fixture-1",
        dated=day,
        due=day,
        terms="Fixture only",
        items=[dict(label="Test", unit="12.34")],
    )
    for action in ("Submit", "Approve", "Issue"):
        post("/capital/decision", id=doc, action=action, evidence="Synthetic test")
    assert api.get(f"/capital/file?doc={doc}&fmt=pdf").content.startswith(b"%PDF")
    claim = post(
        "/capital/receipt",
        bid=1,
        doc=doc,
        amount="12.34",
        dated=day,
        method="EFT",
        ref="fixture-2",
        evidence="Synthetic",
    )
    post("/capital/decision", id=claim, action="Verify", evidence="Synthetic")
    reconcile()
    workflow("A30")
    workflow("A28")
    backup = next((root / "backups").glob("verified-*.db"))
    parent = psutil.Process(proc.pid)
    stats["backend_mib"] = parent.memory_info().rss // 1048576
    children = parent.children(recursive=True)
    stats["window_mib"] = (
        sum(x.memory_info().rss for x in children if x.is_running()) // 1048576
    )
    stats["idle_cpu"] = parent.cpu_percent(5)
    if os.getenv("GITHUB_REF") == "refs/heads/main":
        start = time.monotonic()
        memory = []
        while time.monotonic() - start < 600:
            assert proc.poll() is None
            assert (
                api.get("/api/overview").raise_for_status().json()["received"] == 1234
            )
            memory.append(parent.memory_info().rss // 1048576)
            if len(memory) % 12 == 0:
                print("Consecutive authenticated probes", len(memory), flush=True)
            time.sleep(5)
        stats.update(
            soak_seconds=round(time.monotonic() - start, 1),
            polls=len(memory),
            soak_rss=[min(memory), max(memory)],
        )
        reconcile()
    print(stats, flush=True)
    stop()
    launch(exe)
    login()
    stop()
    install(upgrade=True)
    launch(exe)
    login()
    stop()
    command(app / "Uninstall.exe", "/S", "_?=" + str(app))
    assert db.exists() and not exe.exists() and backup.exists()
    print("Uninstall preserved database")
    with closing(sqlite3.connect(backup)) as src, closing(sqlite3.connect(db)) as dst:
        assert src.execute("pragma integrity_check").fetchone() == ("ok",)
        src.backup(dst)
        assert not dst.execute("pragma foreign_key_check").fetchall()
    with zipfile.ZipFile(dist / "BAE-Portable.zip") as z:
        z.extractall(work)
    portable = work / "BAE" / "BAE.exe"
    launch(portable)
    login()
    stop()
    print("Verified portable restore")
    command(portable, "--offline", "--quiet")
    review = root.parent / "BAE Review"
    print(
        "Isolated workstation check", json.loads((review / "offline.json").read_text())
    )
    shutil.copyfile(backup, review / "backup.db")
    command(portable, "--migration", "--quiet")
    assert json.loads((review / "migration.json").read_text())[
        "existing_rows_preserved"
    ]
    print("Migration rehearsal successful")
    assert int(command(portable, "--layout", input=b"<p>Offline layout</p>")) == 0
    print("Mobile Chromium passed")
    (dist / "metrics.json").write_text(json.dumps(stats, indent=2))


try:
    test()
except Exception:
    if log.exists():
        print(log.read_text(encoding="utf8")[-800:])
    raise
