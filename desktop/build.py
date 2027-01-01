"""Windows build only, using the locked desktop environment."""

import importlib.metadata as metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

dist = Path("dist")
app = dist / "BAE"
nsis = Path(os.environ["ProgramFiles(x86)"]) / "NSIS" / "makensis.exe"
subprocess.run(
    [
        sys.executable,
        "-m",
        "PyInstaller",
        "--clean",
        "--noconfirm",
        "--onedir",
        "--windowed",
        "--noupx",
        "--name",
        "BAE",
        "--icon",
        "desktop/BAE.ico",
        "--paths",
        ".",
        "--add-data",
        "alembic.ini:.",
        "--add-data",
        "migrations:migrations",
        "--add-data",
        "frontend/dist:frontend/dist",
        "--collect-all",
        "tzdata",
        "--copy-metadata",
        "APScheduler",
        "--collect-submodules",
        "apscheduler",
        "--hidden-import",
        "uvicorn.logging",
        "--hidden-import",
        "uvicorn.loops.asyncio",
        "--hidden-import",
        "uvicorn.protocols.http.h11_impl",
        "--hidden-import",
        "uvicorn.lifespan.on",
        "--exclude-module",
        "pytest",
        "--exclude-module",
        "tkinter",
        "desktop/launcher.py",
    ],
    check=True,
)
for file in app.rglob("*.pyc"):
    if "migrations" in file.parts:
        file.unlink()
licenses = app / "Notices"
licenses.mkdir()
for notice in nsis.parent.glob("*icense*.txt"):
    shutil.copyfile(notice, licenses / ("NSIS-" + notice.name))
inventory = []
for pkg in metadata.distributions():
    name = pkg.metadata["Name"]
    if name and name.lower() in ("pillow", "reportlab"):
        raise RuntimeError("Unexpected image dependency")
    if not name:
        continue
    info = dict(
        name=name,
        version=pkg.version,
        license=pkg.metadata.get("License-Expression")
        or (pkg.metadata.get("License") or "See upstream")[:120],
        links=pkg.metadata.get_all("Project-URL"),
    )
    inventory.append(info)
    for file in pkg.files or []:
        if file.name.lower().startswith(
            ("license", "copying", "notice", "authors")
        ) and not file.suffix in (".py", ".pyc"):
            src = Path(pkg.locate_file(file))
            if src.is_file():
                dest = licenses / name / str(file).replace("/", "_")
                dest.parent.mkdir(exist_ok=True)
                shutil.copyfile(src, dest)
shutil.copyfile(Path(sys.base_prefix) / "LICENSE.txt", licenses / "Python.txt")
shutil.copyfile("frontend/package-lock.json", licenses / "frontend-dependencies.json")
shutil.copyfile("desktop/THIRD_PARTY.md", licenses / "README.md")
for pkg in Path("frontend/node_modules").rglob("package.json"):
    if (
        pkg.parent.parent.name != "node_modules"
        and not pkg.parent.parent.name.startswith("@")
    ):
        continue
    for file in pkg.parent.glob("*"):
        if file.is_file() and file.name.lower().startswith(
            ("license", "notice", "copying")
        ):
            shutil.copyfile(
                file,
                licenses
                / (
                    "js-"
                    + str(file.relative_to("frontend/node_modules")).replace("\\", "_")
                ),
            )
(app / "inventory.json").write_text(
    json.dumps(sorted(inventory, key=lambda x: x["name"]), indent=2), encoding="utf8"
)
for doc in (
    "WINDOWS.md",
    "SECURITY.md",
    "RECOVERY_GUIDE.md",
    "WINDOWS_EXECUTABLE_STANDARD.md",
):
    shutil.copyfile(doc, app / doc)
# Reject checkout paths in the launcher, native libraries, frontend and migrations.
origin = str(Path.cwd().resolve())
markers = [
    p.encode(enc)
    for p in (origin, origin.replace(chr(92), "/"))
    for enc in ("utf8", "utf-16le")
]
for path in app.rglob("*"):
    if path.is_file() and path.suffix.lower() in (
        ".exe",
        ".dll",
        ".pyd",
        ".js",
        ".py",
        ".ini",
        ".html",
    ):
        raw = path.read_bytes()
        if any(key in raw for key in markers):
            raise RuntimeError("Embedded checkout path: " + path.name)
items = sorted(app.rglob("*"), reverse=True)
with (
    Path("build/remove.nsh").open("w", encoding="utf-8-sig") as out,
    zipfile.ZipFile(dist / "BAE-Portable.zip", "w", zipfile.ZIP_DEFLATED) as z,
):
    for f in items:
        rel = str(f.relative_to(app)).replace("$", "$$")
        if f.is_dir():
            print(f'RMDir "$INSTDIR\\{rel}"', file=out)
        else:
            z.write(f, f.relative_to(dist))
            print(f'Delete "$INSTDIR\\{rel}"', file=out)
subprocess.run([nsis, "/V2", "/INPUTCHARSET", "UTF8", "desktop/setup.nsi"], check=True)
