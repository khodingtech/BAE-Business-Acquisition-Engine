"""Build an offline Python application using a trusted, extracted SALT 2.0.0 kit."""
from io import BytesIO
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
START = """@echo off
setlocal
cd /d "%~dp0"
echo Running the SALT lead review trial with fictional data...
python -I -S -B trial.pyz --open
if errorlevel 1 (
  echo Extract the complete ZIP to a writable folder and check python --version.
  echo Use Python 3.10 or newer with SQLite.
  pause
)
"""
GUIDE = """SALT 2.0.0  /  Khoding Technologies  /  Lead review trial

Extract the whole ZIP into a new writable folder. Use Python 3.10+ with SQLite.
Double-click Start-Trial.cmd on Windows. No pip installation is needed.
On other systems run python3 -I -S -B trial.pyz --open in this folder.

Open the newest trial-*.html file here if no browser window appears.
Allow a few minutes without interruptions. Review the sample totals on your own
and with SALT. Save your results at the end before closing the browser.
Your browser saves the JSON file in its usual download location.

Only fictional records are used. This tests the calculation from the Business
Acquisition Engine and the optional SALT check. It does not need the full app,
access a real customer database or send results anywhere.
"""


def build(kit, output):
    runtime = kit / "src" / "salt_runtime"
    if not (runtime / "compute" / "engine.py").is_file():
        raise ValueError("Provide the extracted SALT Windows kit.")
    payload = BytesIO()
    with ZipFile(payload, "w", ZIP_DEFLATED) as app:
        for package in ("scripts", "intelligence"):
            app.writestr(package + "/__init__.py", "")
        for file in ("intelligence/salt_pilot.py", "scripts/salt_benchmark.py",
                     "scripts/salt_trial.py", "scripts/salt_trial.html"):
            app.write(ROOT / file, file)
        for file in sorted(runtime.rglob("*.py")):
            app.write(file, file.relative_to(runtime.parent).as_posix())
        app.writestr("__main__.py", "from scripts.salt_trial import main\nmain()\n")
    with ZipFile(output, "x", ZIP_DEFLATED) as kit_zip:
        kit_zip.writestr("SALT-Trial/trial.pyz", payload.getvalue())
        kit_zip.writestr("SALT-Trial/Start-Trial.cmd", START.replace("\n", "\r\n"))
        kit_zip.writestr("SALT-Trial/READ-ME.txt", GUIDE.replace("\n", "\r\n"))


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
