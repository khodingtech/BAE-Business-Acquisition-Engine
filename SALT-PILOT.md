# Verify opportunity totals with SALT

This Windows pilot adds an optional second calculation to the owner’s Lead
intelligence queue. The ordinary queue still works without SALT. Verification
does not contact businesses, change scores or approve outreach.

## Try the synthetic pilot

1. Use a fresh copy of this branch. Follow INSTALLATION.md to install BAE in
   its own folder. Initial BAE package downloads need internet. Close any
   existing BAE server before starting the pilot.
2. Download [SALT-2.0.0-Windows.zip](https://github.com/khodingtech/SALT/releases/download/v2.0.0/SALT-2.0.0-Windows.zip).
   Use `Get-FileHash .\SALT-2.0.0-Windows.zip` in the download folder and
   compare the SHA-256 value with [SHA256SUMS](https://github.com/khodingtech/SALT/releases/download/v2.0.0/SHA256SUMS).
   Extract the ZIP beside the BAE folder. Check that
   `SALT-2.0.0-Windows` contains `src` directly inside it.
   No separate SALT installation or cloud account is required.
3. In PowerShell at the BAE root, run the following command.

~~~powershell
.\scripts\start-salt.ps1 -SaltRoot ..\SALT-2.0.0-Windows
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
.\scripts\start-salt.ps1 -SaltRoot ..\SALT-2.0.0-Windows -CheckOnly
~~~

The launcher checks that Python loaded SALT 2.0.0 from the chosen folder
before creating any database. With `-CheckOnly` it exits after the benchmarks
without starting a server or keeping a pilot database.

The queue benchmark uses a new temporary migrated database, compares output
before and after the check, then measures the median of 11 warmed calls per
path, alternating their order. Timings include queue selection and response
construction, excluding HTTP, browser rendering and application startup.
The two additional timings use stage data in memory and measure aggregation
only. Neither test predicts a specific laptop's speed. Extra verification
adds work. Keep it on demand until a real operator confirms its usefulness.

## Measure a review on your own computer

The portable trial needs Python 3.10+ with SQLite. It bundles SALT and the
same lead calculations used by the pilot. There is no DB, package installation
or internet requirement for this exercise. It does not measure the full BAE
application. Run this command in the repository root to build a fresh ZIP
from the extracted, checksum-verified Windows kit.

~~~powershell
python scripts/build_salt_trial.py ..\SALT-2.0.0-Windows SALT-Lead-Trial.zip
~~~

1. Extract the ZIP and double-click **Start-Trial.cmd**. It writes a new local
   HTML file. Open that file if your browser does not start automatically.
2. Check the reported eligible amount in each of four fictional queues.
   Two show the SALT result. Two ask you to decide on your own. Each method
   includes one wrong and one correct amount. The first method varies.
3. Select **Save results** before closing the tab. The JSON contains versions,
   calculation timings and decisions with fictional amounts. It stays local.
4. Read accuracy first. If accuracy holds, compare seconds spent on the two
   tasks with each method. The separate timing table compares the original
   totals with the same totals plus verification at 100 and 10,000 rows.
   All checks are computed before the decision clock starts.

Repeat from the launcher for new records. An interrupted run, an easier set
of numbers or familiarity with the exercise may change your result. Use this
as an initial usability check. It cannot establish customer demand or a
revenue benefit.
