"""Offline signature scan of tracked files. Never print the matched contents."""

import re, subprocess
from pathlib import Path

patterns = [
    rb"-----BEGIN (?:OPENSSH |EC |RSA )?PRIVATE KEY-----",
    rb"(?:gh[pousr]_|github_pat_|sk-live-|sk_live_|xox[baprs]-)[a-zA-Z0-9_-]{20,}",
    rb"AKIA[A-Z0-9]{16}",
    rb"https?://[^/@\s:]+:[^/@\s]+@",
    rb"(?i)(?:api[_-]?key|client_secret|access_token)\s*[:=]\s*['\"][a-z0-9_/+=-]{16,}",
]


def main():
    paths = subprocess.check_output(["git", "ls-files", "-z"]).decode().split("\0")
    hits = []
    for p in filter(None, paths):
        f = Path(p)
        if (
            f.is_symlink()
            or f.suffix in (".db", ".pem", ".key")
            or f.name == ".env"
            or any(re.search(x, f.read_bytes()) for x in patterns)
        ):
            hits.append(p)
    if hits:
        raise SystemExit("Inspect potential secrets in " + ", ".join(hits))
    print("Checked", len(paths) - 1, "tracked files")


if __name__ == "__main__":
    main()
