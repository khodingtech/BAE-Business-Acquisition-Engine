"""Print every advisory. Known open findings block production independently of CI."""

import json, subprocess, tempfile
from pathlib import Path


def main():
    with tempfile.TemporaryDirectory() as folder:
        pins = Path(folder) / "installed.txt"
        pins.write_bytes(subprocess.check_output(["uv", "pip", "freeze"]))
        proc = subprocess.run(
            [
                "uvx",
                "pip-audit",
                "--disable-pip",
                "--no-deps",
                "-r",
                str(pins),
                "-f",
                "json",
            ],
            stdout=subprocess.PIPE,
        )
        issues = []
        for pkg in json.loads(proc.stdout)["dependencies"]:
            if "skip_reason" in pkg:
                raise SystemExit("Unaudited package: " + pkg["name"])
            for v in pkg["vulns"]:
                issues.append(v["id"])
                print(
                    "::warning::Production blocked",
                    pkg["name"],
                    pkg["version"],
                    v["id"],
                    v["aliases"],
                    "fixes",
                    v["fix_versions"],
                )
        if proc.returncode:
            raise SystemExit(proc.returncode)
        if issues:
            raise SystemExit("Dependency audit findings must be resolved")
        print("Dependency scan complete. No known advisories reported.")


if __name__ == "__main__":
    main()
