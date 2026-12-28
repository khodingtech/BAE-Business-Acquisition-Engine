# Verify opportunity totals with SALT

This Windows pilot adds an optional second calculation to the owner’s Lead
intelligence queue. The ordinary queue still works without SALT. Verification
does not contact businesses, change scores or approve outreach.

## Try the synthetic pilot

1. Use a fresh copy of this branch. Follow INSTALLATION.md to install BAE in
   its own folder. Initial BAE package downloads need internet. Close any
   existing BAE server before starting the pilot.
2. Put the extracted SALT Integration kit in a sibling folder named
   SALT-Integration, with src directly under it. You can also use a trusted
   SALT checkout at commit 4a0eb117884bca4c75446e69ebb5ffafca5d18ec.
   Both use the services.12 runtime. No pip install or cloud account is
   required for this integration.
3. In PowerShell at the BAE root, run the following command.

~~~powershell
.\scripts\start-salt.ps1 -SaltRoot ..\SALT-Integration
~~~

4. Open http://127.0.0.1:8000, create a test account and select Lead
   intelligence. Click **Verify totals with SALT**. Check for 100 matches
   even though the page shows only 50. These businesses have no approved
   estimates, so zero eligible value is expected. Filter the queue and verify
   again. The browser shows the time for the additional check only.
5. Press Ctrl+C to stop. Each launch creates a new data/salt-pilot-*.db
   file. Keep the printed path if you need to inspect it. Stop the process
   before deleting its test database and matching sidecar files. To return
   to ordinary work use scripts/start.ps1 from your normal BAE installation.

## Meaning of the result

The API compares two calculations on the same filtered snapshot. The four
checks cover lead count, high priority, proposal review and the sum of eligible
estimates in integer cents. The comparison does not validate the underlying
sales decisions, eligibility rules, consent or market demand. The returned
breakdown counts eligible estimates separately so zero-value estimates count.

Verification is explicit and uses one worker. After the normal lead refresh
releases its SQLite lock, the adapter writes only stage numbers, eligibility
flags and eligible amounts in cents to a temporary local CSV. It sends no
names, IDs, notes, contact details, search filters or URLs to SALT Engine.
Normal cleanup removes that file even after calculation errors. A forced
process exit can leave temporary files behind. Use synthetic inputs only.
No persistent SALT data store or database migration is added.

A mismatch, unavailable runtime, unsafe display range or processing error
leaves the ordinary calculation visible without a verified breakdown.
A new queue request clears the previous check. Empty selections are labelled
separately. Save and export actions cannot be combined with verification.

## Reproduce the measurements

Run the following from a fresh PowerShell session in the development folder.

~~~powershell
$env:PYTHONPATH = (Resolve-Path ..\SALT-Integration\src).Path
.\.venv\Scripts\python.exe -m scripts.salt_benchmark
~~~

The queue benchmark uses a new temporary migrated database, compares output
before and after the check, then measures the median of 11 warmed calls per
path, alternating their order. Timings include queue selection and response
construction, excluding HTTP, browser rendering and application startup.
The two additional timings use stage data in memory and measure aggregation
only. Neither test predicts a specific laptop's speed. Extra verification
adds work. Keep it on demand until a real operator confirms its usefulness.
