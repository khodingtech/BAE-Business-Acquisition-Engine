# Windows 11 acceptance

Use Git for Windows, Node 24 LTS with npm, uv and a private local NTFS folder. Installation retrieves Python 3.12. Use PowerShell in the repository. Stop on any failed command. For an upgrade first pause Autopilot, stop the server with Ctrl+C and follow [recovery](RECOVERY_GUIDE.md). Preserve your old database and version.

~~~powershell
git status --short
git pull --ff-only origin main
git rev-parse HEAD
.\scripts\install.ps1
.\.venv\Scripts\playwright.exe install chromium
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe tests\browser.py
.\.venv\Scripts\python.exe -m scripts.pilot_benchmark
.\.venv\Scripts\python.exe -m scripts.stability
$env:KH_DB = Join-Path $env:TEMP "accept-$([guid]::NewGuid()).db"
.\scripts\start.ps1
~~~

Compare the SHA with the verified candidate. Use only synthetic records in this temporary database. Open http://127.0.0.1:8000 and register a unique owner password. Record version, hardware, available space, timings and errors without customer information.

1. Preview a synthetic import twice and check duplicate handling. Review Intelligence and missing evidence. Automated tests use mocked pages. Leave live audits off.
2. Inspect Lead Intelligence, CRM assignments and restricted access as an employee. Confirm missing consent blocks outreach. Review Studio draft and approval history.
3. Use synthetic acceptance evidence only in the isolated exercise. Check a draft cannot receive payments. Confirm only verified allocations reduce receivables. Compare Finance with Overview.
4. Use Autopilot dry run, inspect skipped records, pause it and record the database path. Stop with Ctrl+C and restart in the same window. Verify records and test a separate restore. Record problems with keyboard navigation, dark mode and narrow windows.
5. Keep real validation separate. Follow [the controlled procedure](docs/REAL_VALIDATION.md) only with independently verified identities and express target permission. Raja Hardware, JZ Motor Spares and Jeschix Automotive Engineering remain unverified. No contact or live checks performed.

If startup fails, check disk space, port 8000, running instances and folder permissions. Do not remove a lock or reset a database. If Chromium is missing repeat the install command. Close the test shell to clear KH_DB. Do not cut over until gates are cleared.

## Genesis acceptance record

For the extracted kit follow QUICK_START.md instead of Git commands. Stop the server before tests. Record SHA or kit hash, OS build, processor, memory, available space and pass or fail per module. Record only redacted diagnostics. Check private NTFS access and device encryption, preserve a separate encrypted backup, restore it to a different path and compare business IDs, approvals and balances. In the installed folder run the following for a longer isolated check on AC power with sleep disabled for the session.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.stability --minutes 60
~~~

Print or save the output privately and note any warnings. Report user-visible delays and failed tasks. Never mark production accepted based on a benchmark alone.
