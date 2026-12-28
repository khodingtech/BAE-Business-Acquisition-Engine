"""Run the portable build and check correct and incorrect answers offline."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from playwright.sync_api import sync_playwright


def cents(text):
    return int(text.replace("R", "").replace(" ", "").replace(".", ""))


def review(page, report, correct):
    page.goto(report.as_uri())
    for i in range(4):
        page.locator("#go").click()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        total = 0
        rows = page.locator("tbody tr")
        assert rows.count() == 6
        for row in rows.all():
            _, include, amount = row.locator("td").all_text_contents()
            if include == "Yes":
                total += cents(amount)
        match = total == cents(page.locator("#claimed").inner_text())
        if page.locator("#hint").count():
            assert ("confirms" in page.locator("#hint").inner_text()) == match
        page.locator("#yes" if match == correct else "#no").click()
    with page.expect_download() as download:
        page.locator("#save").click()
    result = json.loads(download.value.path().read_text(encoding="utf-8"))
    assert result["synthetic"] and result["salt"] == "2.0.0"
    assert [r["rows"] for r in result["calculations"]] == [100, 10000]
    assert len(result["decisions"]) == 4
    for mode in ("Manual", "With SALT"):
        group = [a for a in result["decisions"] if a["method"] == mode]
        assert len(group) == 2 and sum(a["accepted"] for a in group) == 1
        assert all(a["correct"] == correct and a["decision_ms"] >= 0 for a in group)
        summary = next(s for s in result["summary"] if s["method"] == mode)
        assert summary["correct"] == 2 * int(correct)
        assert summary["seconds"] == sum(a["decision_ms"] for a in group) / 1000


def check(kit, output):
    subprocess.run([sys.executable, "scripts/build_salt_trial.py", kit, output], check=True)
    with TemporaryDirectory(prefix="SALT trial ") as tmp, sync_playwright() as pw:
        with ZipFile(output) as archive:
            archive.extractall(tmp)
        folder = Path(tmp) / "SALT-Trial"
        subprocess.run([sys.executable, "-I", "-S", "-B", "trial.pyz"],
                       cwd=folder, check=True, timeout=90)
        report, = folder.glob("trial-*.html")
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        try:
            page = browser.new_page(offline=True)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.set_default_timeout(5000)
            for width, height, correct in [(1366, 768, True), (375, 740, False)]:
                page.set_viewport_size(dict(width=width, height=height))
                review(page, report, correct)
            assert not errors, errors
        finally:
            browser.close()
    print("Offline SALT trial passed desktop and narrow layouts, scoring and JSON download")


if __name__ == "__main__":
    check(Path(sys.argv[1]), Path(sys.argv[2]))
