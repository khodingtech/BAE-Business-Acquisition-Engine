# Verification from repository root

After scripts/install.ps1 in Windows PowerShell run the whole suite in order.

~~~powershell
npm.cmd --prefix frontend run build
.\.venv\Scripts\playwright.exe install chromium
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe tests/browser.py
~~~

API tests use a fresh disposable database per case, mock external web requests and test SQLite integrity. The browser test starts its own loopback server and temporary database. Tests never transmit messages or process funds. Run the browser test only after a successful production build. Windows CI passed for f5f31d0. The revised startup workflow also passed at b257571. The Python client emits a Starlette httpx deprecation warning.

For manual acceptance verify the backup steps in DATABASE.md on disposable data. Test a public website only after permission. Verify page evidence against the actual response. Measure resource use on the target machine and document results before release.

## Local benchmark

After installation run from the repository root in PowerShell.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.benchmark
~~~

Uses a separate temporary SQLite file with 100 synthetic rows. Startup measures process launch to /setup after a separate migration. Overview is median latency across 50 sequential authenticated requests. CPU is backend CPU relative to one core during those requests. RSS is a snapshot afterward. Lookup is the median of 100 warm primary-key reads. One audit uses a mocked HTTP transport and real HTML processing, scoring and persistence. One score job includes claim and commit without scheduler wait. Repeat on the founder laptop with normal workloads closed.

Linux reference run on an AMD EPYC 9V74 virtual environment, two CPU-equivalents and 8 GiB cgroup limit. Migration 36.493 ms, startup 1548.13 ms, overview 3.958 ms, CPU 70.3%, RSS 77.33 MiB, lookup 0.017 ms, mocked audit 76.963 ms and job 5.195 ms. These are observations on the development host only.

## Day 2 verification

The 0.2.0 Linux run passed 23 pytest cases and the Chromium test, with mock transport for website and feed access. The same host measured startup 934.32 ms, migration 13.888 ms, backend RSS 77.83 MiB, CPU 77.3% of one core under continuous requests, median overview 2.213 ms, lookup 0.021 ms, mocked audit 74.977 ms and score job 3.511 ms. These are individual runs, not a performance comparison. CI results are attached to the commit under GitHub Actions → Verify.

## Day 3 verification

Run the installation and Chromium commands above, then from the repository root in Windows PowerShell run both measurements.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.benchmark
.\.venv\Scripts\python.exe -m scripts.audit_benchmark
~~~

Both scripts use disposable databases. The second samples summed RSS of the Python process and its descendants every 50 ms. Summed RSS may count shared pages more than once and miss brief peaks. The timed section includes policy delays, request construction, parsing, optional offline Chromium and persistence. DNS and HTTP responses are mocked. The fixture declares a 900 px wide box on a 390 px viewport. No live network speed or user-site accessibility is measured.

Linux reference, AMD EPYC 9V74 virtual host, two CPU-equivalents and 8 GiB cgroup limit, 0.3.0. Static audit 2080.73 ms and 68.05 MiB peak tree RSS. Offline Chromium audit 6359.18 ms and 715.46 MiB peak tree RSS. Observed overflow 518 px including browser margins. Separate backend benchmark measured startup 1857.54 ms, migration 19.61 ms, 84.78 MiB RSS, 67.4% of one CPU during requests, median overview 2.84 ms, lookup 0.02 ms and score job 15.106 ms. These are single-run measurements. No founder laptop results are implied.

The suite exercises pinning, robots, re-resolution, redirect rejection, limits, HTTP and browser failures, idempotency, cancellation, interrupted jobs, scores, recommendations, approvals, comparisons and exports. The final browser restart uses tests/fixture_app.py with a transport restricted to fixture.invalid and no remote access. The production launcher uses backend.app exclusively.

## Day 4

Run the installation and verification commands above, then run the lead benchmark in a fresh process.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.lead_benchmark
~~~

The benchmark creates a temporary, isolated database and loads 100 synthetic businesses without audits. On the Linux AMD EPYC 9V74 virtual host with two CPU-equivalents and an 8 GiB limit, initial scoring and queue retrieval took 51.438 ms. Eleven warm samples per operation gave medians of 3.577 ms for queue retrieval and 6.714 ms for briefing generation. Benchmark process RSS was 56.76 MiB. These are in-process database and rule measurements excluding HTTP, browser rendering and website traffic. Repeat on the founder's machine.

Added isolated API and database checks for unknown and stale evidence, low coverage, boundaries, weight versions, reviewed restrictions, duplicate detection, service conflicts, dependencies, package costs and discounts, segment exports, proposal outcomes, briefing counts and restarted jobs. Chromium also verifies lead search, segment download, package preview and persistence, scoring and catalogue navigation and briefing export. The populated migration test exercises 002 through 003 to 004.

The separate Day 4 application benchmark on this host measured 31.595 ms migration, 1753.77 ms startup, 5.427 ms median overview, 67.6% of one core during the request loop, 85.77 MiB backend RSS, 0.021 ms median lookup, 2065.331 ms mocked audit and 7.669 ms score job.

## Day 5 · Sales verification

After installing and running the suite above, benchmark the CRM from the repository root.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.benchmark --sales
~~~

The isolated run uses 1,000 synthetic businesses and 1,000 synthetic tasks. Credentials are ephemeral. Eleven sequential requests per CRM endpoint give median latency. Timeline timing is a separate direct SQL read. An employee signs in, replaces a temporary password and requests the current permission set. No live website is needed. The local benchmark ran on Linux, AMD EPYC 9V74, two CPU-equivalents and an 8 GiB cgroup limit. It can vary with concurrent test workloads.

| Measurement | Development host |
|---|---:|
| Startup after migration | 2482.42 ms |
| Backend RSS | 90.62 MiB |
| Pipeline page | 30.837 ms |
| Profile | 10.655 ms |
| Tasks page | 19.805 ms |
| Timeline SQL | 0.016 ms |
| Sales analytics | 31.699 ms |
| Employee permission API | 6.182 ms |

Additional regressions exercise endpoint authentication, grant changes and revocation, employee record scope, password replacement, snapshot restoration, 004 upgrades, historical data integrity, closure and reopening, suppression, dependencies, interrupted tasks, recurrence, activities, offer approval, onboarding replay, renewal and receipt separation. Browser coverage adds CRM filtering, task entry, creating an employee, report download, expired owner authentication, password change and the employee's scoped board.

## Day 6 · Document Studio

Run the standard installation, Chromium setup, pytest and browser commands above. Then run the following in PowerShell.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.benchmark --studio
~~~

This exercise uses a temporary server, disposable database, synthetic businesses and a mocked website transport. Eleven sequential samples per operation yield median elapsed milliseconds over localhost. Approval timing includes creating a draft, requesting review and recording internal approval. The batch measures one sequential set of twenty drafts. This does not simulate sending, signing or receiving payments.

Thirteen added tests exercise authentication, reassignment, verified findings and package data, incomplete evidence, tax and discount arithmetic, historical versions, channel restrictions, upload and template safety, document expiry, interrupted work, backup and restoration, populated 005 migration, format coverage, archive and stale reminder cancellation. The tampering test disables the immutable-edition trigger in its own disposable database only to verify independent checksum detection. Chromium covers quotation composition, editing, approving, downloading three formats and vault retrieval.

Linux development run on AMD EPYC 9V74 with two CPU-equivalents and an 8 GiB cgroup limit. Startup after migration took 2391.14 ms. Backend RSS was 90.34 MiB. Median proposal creation was 13.090 ms, quotation creation 11.355 ms, PDF 18.205 ms, preview 4.776 ms, search 14.628 ms and creation through approval 36.465 ms. Twenty sequential drafts took 315.284 ms. Repeat on the founder's Windows computer before hardware acceptance.

## Day 7 verification

Linux production build, 108 Python tests (82 prior plus 26 new, 60.00 seconds, one Starlette TestClient warning) and isolated Chromium passed. Chromium created and activated a health workflow after preview. The synthetic master used mocked website responses, reviewed services and pricing, two Studio drafts and one approved internal task. The interrupted worker exited with code 77 between task insertion and checkpoint commit. The task rolled back, the previous step stayed complete, and two recovery calls plus reapproval produced exactly one task. Tests also covered a populated 006 upgrade and a restored paused backup.

Run from the repository root with the server stopped. Protect the original database before upgrading.

~~~powershell
if (Test-Path .\data\local.db) {
  .\.venv\Scripts\python.exe scripts\snapshot.py data\local.db "data\before-day7-$([guid]::NewGuid()).db"
  if ($LASTEXITCODE) { throw 'Backup failed' }
}
.\scripts\install.ps1
.\.venv\Scripts\playwright.exe install chromium
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe tests\browser.py
.\.venv\Scripts\python.exe -m scripts.pilot_benchmark
.\scripts\start.ps1
~~~

Development Linux AMD EPYC 9V74, 3 logical CPUs, 9.73 GiB visible. Fresh temporary database with 1,000 synthetic businesses and 100 queued single-step runs, three definitions, interrupted claim and simulated timeout. No network audits. In-process imports through migration and first response took 1,178.64 ms. RSS was 88 MB after startup and 89 MB idle with 1% process CPU over four seconds. Median validation 0.032 ms, enqueue 3.154 ms, dashboard 9.553 ms, direct worker tick 6.512 ms and checkpoint plus event commit probe 0.490 ms. Recovery took 1.812 ms, verified backup 125.641 ms and scheduled dispatch through observed completion 1,029.51 ms. Direct calls achieved 87.12 ticks/s with scheduling delays removed. Normal dispatch is capped at one tick per second. Founder laptop measurements remain outstanding.

The first Windows run passed 107 tests and rejected the restore fixture path. The fixture now resolves its temporary directory before creating the file, matching the production backup directory calculation. Path and symlink guards remain intact.

## Day 8 · Capital

Stop the server and open PowerShell at the repository root. For non-default installations substitute the actual source file. Keep the verified snapshot confidential.

~~~powershell
git pull --ff-only origin main
if (Test-Path .\data\local.db) {
  .\.venv\Scripts\python.exe scripts\snapshot.py data\local.db "data\before-day8-$([guid]::NewGuid()).db"
  if ($LASTEXITCODE) { throw 'Backup failed' }
}
.\scripts\install.ps1
.\.venv\Scripts\playwright.exe install chromium
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe tests\browser.py
.\.venv\Scripts\python.exe -m scripts.capital_benchmark
.\scripts\start.ps1
~~~

Linux locked dependencies, TypeScript build, 134 Python tests (108 prior and 26 additional cases) and Chromium passed. One Starlette TestClient deprecation warning. The browser exercised both the old ledger and Capital including issue, invoice preview, PDF, ageing, a payment claim, verification and the paid state. The synthetic API test progressed from qualification to a reviewed proposal, accepted quotation, accepted offer, onboarding, invoice and full payment. Migration tests populated 007 before upgrading. Interrupted F01 recovery simulated a transaction rollback and repeated dispatch.

Reconciliation test in ZAR. An invoice of 100.01 received 20.00 and a further allocation of 80.01 from a 100.00 receipt. Refunding the unapplied 19.99 and reversing 10.00 from the first allocation gave 90.01 net movement. A credit of 10.00 closed the invoice. Opening 50.00 plus net movement gave 140.01 closing recorded cash. Outstanding and unapplied totals were zero.

Benchmark on Linux AMD EPYC 9V74, 3 logical CPUs, 9.73 GiB visible. Fresh isolated database with 1,000 issued invoices and 1,000 verified payments. Restored 100,000.00 billed, 75,000.00 paid and 25,000.00 outstanding. One additional recurring draft was excluded. No live financial or customer actions.

| Measurement | Milliseconds |
|---|---:|
| In-process import, migration and first response | 1013.144 |
| Draft through issue, median transaction | 1.004 |
| Claim through allocation, median transaction | 0.729 |
| Receivables API | 12.045 |
| Financial overview API | 12.340 |
| Executive API | 13.502 |
| Profitability API | 5.769 |
| Invoice register CSV | 16.805 |
| Summary PDF | 15.812 |
| Recurring draft adapter | 1.725 |
| SQLite snapshot | 26.353 |
| Restore copy | 22.339 |

RSS was 89 MiB after startup and 92 MiB with the test data. API values are TestClient medians. Transaction timings exclude HTTP and human review. Snapshot timings include SQLite integrity checks. Additional restored document and balance checks ran separately. These are development measurements only.

## Day 9 candidate

Run [Windows verification](FOUNDER_ACCEPTANCE.md). Linux local suite passed 161 cases with 92% statement coverage across backend, automation, intelligence, connectors and reports. The 134 baseline cases were retained with updated expectations for retired write paths, verification dates and migration head. TestClient now uses httpx2 to address the Starlette warning. Ruff F/E9, tracked secret signatures, lock and installed dependency checks, production build and npm audit passed. Python audit reported SEC-01.

AMD EPYC 9V74 Linux guest, 3 logical CPUs and 9.73 GiB. scripts.stability seeded 1,000 invoices and payments (R100,000 invoiced, R75,000 received, R25,000 due, R0 difference after restore). Startup 1,283 ms, overview 25.729 ms, receivables 21.387 ms, backup 33 ms, restore 33.44 ms. With 1,000 businesses and 100 jobs, all completed over 120.56 seconds, 117 polls, median executive response 23.04 ms, RSS 101–108 MiB, CPU 4.7%. Browser process RSS sum 502 MiB on an offline fixture includes shared pages. Database and sidecars grew from 2,318,336 to 8,445,552 bytes including added records. Separate scripts.pilot_benchmark run under load recorded startup 5,365 ms, sampled idle CPU 0%, idle RSS 90 MiB and scheduled dispatch through completion 1,004 ms. Short development samples only.

## Day 10 · Genesis candidate

Local locked install checks, Ruff F/E9, secret signature checks, Vite production build and Chromium workflows passed. 162 cases passed in 84.07 seconds with 92% Python statement coverage. One new case covers workflow state fidelity. All 161 previous cases remain. The acquisition test includes mocked website verification, CRM, proposals, quote acceptance, onboarding, payment, reporting and restored process recovery. The suite rechecks legacy rejection, populated migrations, immutable issuance, approval, simultaneous verification, corrections, missed schedules and recurring billing. No payments or messages leave the test environment.

The isolated Linux finance workload used 1,000 issued invoices and 1,000 recorded payments. R100,000.00 invoiced minus R75,000.00 verified left R25,000.00 outstanding after restore. Difference R0.00. Startup 1,851.912 ms, initial RSS 90 MiB, invoice through issuance 1.633 ms, claim verification and allocation 1.233 ms, overview 26.089 ms, backup 79.474 ms and restore 58.176 ms. These timings describe a development guest with 3 logical processors and 9.73 GiB RAM.

Run python -m scripts.stability --minutes 60 from the installed environment. It seeds 1,000 synthetic businesses, submits 100 initial A30 checks and 10 more every three minutes, polls the executive query, checks distinct origins and completion notifications and restores the final snapshot. The injection clock exercises the shared worker queue. Calendar misfire policies have separate regression tests. Browser memory is the initial offline Chromium process RSS sum and may count shared pages more than once. The cleanup check is point-in-time. The soak began before the UI and recent jobs read-query corrections. Those changes do not affect worker execution and were tested separately.

Measured 3,600.67 seconds, 3,529 polls, 290/290 completed with distinct origins and one matching completion notice per job. Final verified backup restored all 290 completions. No missed or skipped tick warnings in the soak log. Median executive query plus count 15.809 ms, peak 349.049 ms. Process CPU 2.6%, RSS 102–115 MiB, first 102 and final 113. Database plus sidecars grew from 2,318,336 bytes after finance seeding to 9,149,136 bytes including added records and WAL. Offline Chromium RSS sum 503 MiB and no remaining Chromium child at the cleanup check. This hour does not establish overnight stability or founder hardware acceptance.

## Windows Desktop Edition

The desktop job builds on Windows Server 2025 using locked PyInstaller 6.22.3, Python 3.12 and x64 payloads with the NSIS 3.13.0 WOW64 wrapper. Each run checks the frozen payload before packaging approval. See desktop/inspect_pe.py, desktop/contracts.ps1 and desktop/smoke.py. The smoke test runs from a temporary path with spaces and Unicode, an isolated local data root and a system-only PATH. Its Python test driver is separate from the application. The hosted machine still has build tools installed. The app only uses packaged code and the machine's Edge installation.

The first trial exposed NSIS /D argument quoting in the harness and incomplete static resolution of Common Controls v6 and forwarded 32-bit API sets. The harness now uses the documented unquoted final path and checks installed bytes. The inspector uses manifest-directed components and Windows contract resolution. Run 53039238154 on desktop-rc passed with 92 images, 7,541 normal imports, 5 delay imports, 239 forwarder resolutions and zero errors. Synthetic R12.34 reconciled before restart, after restart, after reinstall and after restore to portable. No real payments or communications occurred.

The release run records exact measurements in metrics.json and executable-validation.txt. Cold window time includes initial migration and Edge title detection. Summed child RSS may count shared pages more than once. Idle CPU is the backend sample over five seconds. The installed soak polls the authenticated overview every five seconds for ten minutes on main. The earlier one-hour source soak is a separate measurement. A same-build reinstall exercises the upgrade path, not a cross-version upgrade from an earlier desktop release. Test the real Lenovo hardware and offline user workflow before acceptance.

The first ten-minute installed soak on main stopped after a polling connection closed without a response at the five-second idle boundary. No artifact was published. Desktop Uvicorn now allows 15 seconds of idle keep-alive while probes remain five seconds apart. No failed probes are ignored or retried. Check the final metrics and job logs for the full rerun.

## Desktop RC2

Compared 14 isolated multi-page PDF samples before and after replacement using pdftotext -layout. Extracted text and page breaks matched across these Studio-format samples, including quotation, invoice and management-report cases. The legacy and intelligence layouts use a separate A4 text flow and can paginate differently. The Windows standard fonts use WinAnsi. Unsupported characters appear as escape sequences. Check real brand and customer names before use. New regressions parse generated documents and check literal input, totals, A4 pagination, document identifiers and lack of active actions. Migration rehearsals cover revisions 007–009 and reject live sidecars. PC verification on Server CI cannot establish physical Windows 11 acceptance.
