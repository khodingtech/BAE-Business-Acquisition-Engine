# Start here · Business Acquisition Engine 0.9.2-rc.2 source setup

For normal desktop installation use [the Windows installer guide](WINDOWS.md). These instructions are for the separate source archive.
Khoding Technologies uses this local workspace to research businesses, prioritise leads, prepare documents and reconcile manual financial records. This candidate is for evaluation. Use synthetic data until the [release gates](RELEASE_CHECKLIST.md) are cleared. It cannot verify bank transactions, establish marketing consent, guarantee sales or replace an accountant.

## 1. Install on Windows 11

Use a trusted private Windows account, local NTFS storage and a short folder path outside OneDrive. Install Node.js 24 LTS with npm and Astral uv. Internet access is needed for the first installation. uv obtains Python 3.12. No subscription or card is required.

Download **Genesis-Windows-RC** from the verified GitHub Actions run. Extract the outer artifact into an empty folder. Open PowerShell there. Compare the displayed hash with the independently supplied candidate hash. Stop if either differs.

~~~powershell
$zip = Get-Item .\Business-Acquisition-Engine-0.9.2rc2-Windows-RC.zip
$actual = (Get-FileHash $zip.FullName -Algorithm SHA256).Hash
$actual
if ($actual -ne (Get-Content "$($zip.FullName).sha256").Split(' ')[0]) { throw 'Wrong checksum' }
Expand-Archive -LiteralPath $zip.FullName -DestinationPath .\Genesis
Set-Location .\Genesis
~~~

If using a clean tagged Git checkout instead, open PowerShell in the repository and start here. If upgrading, first follow [Recovery](RECOVERY_GUIDE.md). Never extract over an existing installation.

~~~powershell
node --version
uv --version
.\scripts\install.ps1
.\.venv\Scripts\playwright.exe install chromium
.\scripts\start.ps1
~~~

Run one command at a time and stop on errors. Leave the terminal open. Visit http://127.0.0.1:8000 and create the owner immediately with a unique password. Set up on a machine without other untrusted users. Keep the app local. Refreshing the page requires signing in again. Stop with Ctrl+C. Run the last command again from the same folder to reopen the same database. The default is data\local.db unless KH_DB overrides it.

## 2. Try a safe walkthrough

1. **Overview** shows record counts and verified receipts. In **Businesses**, preview a synthetic entry without a website. Save it once and preview it again to check duplicate handling.
2. **Intelligence** stores website findings and sources. Leave external checks off during synthetic practice. Only audit explicitly permitted websites. **Lead intelligence** explains scoring, missing evidence and possible service matches. Never supply invented evidence to unlock a workflow.
3. **Sales CRM** connects the same business to its pipeline, contacts, assignments and tasks. Under Team, create a least-privileged employee and check their restricted view. Public contact details do not establish marketing permission.
4. **Document Studio** → New document uses the selected business and service scope. Review evidence, version, prices, exclusions and expiry. Keep proposals and quotes internal. Approval, delivery and customer acceptance are separate decisions.
5. **Autopilot** → Library → A30 checks database health. Choose Dry run, inspect the plan, save inactive, activate and run once. Inspect steps, retries and skipped records. **Automations** lists recent jobs. Leave external workflows inactive. Closing the application stops local scheduling.
6. **Finance** → Invoices is the only route for new invoices. Require approval and documented actual delivery before recording issuance. Payment claims require independent verification and allocation. Compare Receivables with Executive. Historical entries remain separate. Never transact or record invented acceptance in a live file. Use the isolated tests for this flow.
7. Pause work, stop the application and practise [backup and restore](RECOVERY_GUIDE.md). Check the same records after restart. Use the [acceptance checklist](FOUNDER_ACCEPTANCE.md) for benchmarks and [user guide](USER_GUIDE.md) for details.

If startup fails, check port 8000, available disk space and the private folder permissions. If scripts are blocked by policy, use a trusted administrator to review the downloaded files. Keep security policy enabled. If the browser is missing, repeat the Chromium installation. For a database error, preserve all files, stop other instances and consult Recovery before retrying.
