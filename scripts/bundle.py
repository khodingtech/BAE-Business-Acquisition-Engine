"""Build the Windows source kit from reviewed Git blobs, independent of checkout EOL."""

from hashlib import sha256
from pathlib import Path
import subprocess
import tomllib
from zipfile import ZipFile, ZipInfo

from check_secrets import main as scan


def build():
    scan()
    entries = {}
    for line in (
        subprocess.check_output(["git", "ls-files", "--stage"]).decode().splitlines()
    ):
        meta, name = line.split("\t")
        mode, oid, stage = meta.split()
        if mode != "100644" or stage != "0":
            raise ValueError(f"Unreviewed file mode or conflict: {name}")
        if name in {".gitignore", ".github/workflows/test.yml"}:
            continue
        if name not in {
            "uv.lock",
            "LICENSE",
            "pyproject.toml",
            "alembic.ini",
            "data/.gitkeep",
            "frontend/public/engine.svg",
            "desktop/BAE.ico",
            "desktop/setup.nsi",
            ".github/workflows/desktop.yml",
            "docs/brand/overview.png",
            "docs/brand/khoding-technologies.webp",
            "docs/brand/engine.png",
            "docs/brand/autopilot.png",
        } and Path(name).suffix not in {
            ".md",
            ".py",
            ".ps1",
            ".tsx",
            ".js",
            ".css",
            ".html",
            ".json",
        }:
            raise ValueError(f"Unexpected release file: {name}")
        if name.startswith("data/") and name != "data/.gitkeep":
            raise ValueError("Operational data prohibited")
        entries[name] = oid
    manifest = Path("scripts/windows-files.md").read_text().splitlines()
    if sorted(entries) != manifest[2:]:
        raise ValueError(
            "Review the release file list against scripts/windows-files.md"
        )
    with subprocess.Popen(
        ["git", "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as git:
        files = {}
        for name, oid in sorted(entries.items()):
            git.stdin.write((oid + "\n").encode())
            git.stdin.flush()
            actual, kind, size = git.stdout.readline().split()
            if actual.decode() != oid or kind != b"blob":
                raise ValueError(name)
            files[name] = git.stdout.read(int(size))
            if git.stdout.read(1) != b"\n":
                raise ValueError("Truncated object")
        git.stdin.close()
    if git.returncode:
        raise RuntimeError("Git read failed")
    version = tomllib.loads(files["pyproject.toml"].decode())["project"]["version"]
    path = Path("dist") / f"Business-Acquisition-Engine-{version}-Windows-RC.zip"
    path.parent.mkdir(exist_ok=True)
    with ZipFile(path, "w") as out:
        for name, content in files.items():
            entry = ZipInfo(name)
            entry.create_system = 0
            out.writestr(entry, content)
    with ZipFile(path) as archive:
        if archive.testzip() or any(archive.read(n) != v for n, v in files.items()):
            raise ValueError("Archive verification failed")
    checksum = sha256(path.read_bytes()).hexdigest() + "  " + path.name
    path.with_suffix(".zip.sha256").write_bytes((checksum + "\n").encode())
    print(checksum)


if __name__ == "__main__":
    build()
