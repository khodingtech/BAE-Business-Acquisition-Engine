<p align="center">
  <img src="docs/brand/engine.png" width="144" height="144" alt="Business Acquisition Engine logo">
</p>

<h1 align="center">BAE — Business Acquisition Engine</h1>

<p align="center">
  <strong>From first lead to verified payment.</strong><br>
  Khoding Technologies · South Africa
</p>

<p align="center">
  <a href="WINDOWS.md"><img alt="Windows 11" src="https://img.shields.io/badge/Windows-11-4939C9?style=flat-square"></a>
  <a href="ARCHITECTURE.md"><img alt="Local-first with SQLite" src="https://img.shields.io/badge/local--first-SQLite-74FFF1?style=flat-square"></a>
  <a href="RELEASE_CHECKLIST.md"><img alt="0.9.2-rc.2 desktop candidate" src="https://img.shields.io/badge/0.9.2--rc.2-Desktop-AD70FF?style=flat-square"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-Proprietary-555555?style=flat-square" alt="License: Proprietary"></a>
</p>

<p align="center">
  <a href="https://github.com/khodingtech/BAE-Business-Acquisition-Engine/actions/workflows/test.yml"><img alt="Windows verification on main" src="https://github.com/khodingtech/BAE-Business-Acquisition-Engine/actions/workflows/test.yml/badge.svg?branch=main"></a>
  <a href="https://github.com/khodingtech/BAE-Business-Acquisition-Engine/actions/workflows/desktop.yml"><img alt="Desktop packaging and launch tests" src="https://github.com/khodingtech/BAE-Business-Acquisition-Engine/actions/workflows/desktop.yml/badge.svg?branch=main"></a>
</p>

<p align="center">
  <a href="WINDOWS.md"><strong>Windows desktop</strong></a> · <a href="QUICK_START.md">Source setup</a> ·
  <a href="USER_GUIDE.md">User guide</a> ·
  <a href="CHANGELOG.md">Release notes</a> ·
  <a href="SECURITY.md">Security</a> · <a href="LICENSE">Proprietary license</a>
</p>

Business Acquisition Engine is a local CRM for small agencies. Research a business, turn verified findings into a proposal, and track the invoice and payment in South African rand. The customer record stays on your Windows PC.

No subscription, hosted database or AI key is required. Desktop bundles its runtime and uses installed Microsoft Edge. Source setup downloads dependencies. Website checks require permission and internet access. The app never sends outreach or moves money.

> **Release candidate for evaluation.** Use synthetic records while [production checks](RELEASE_CHECKLIST.md) remain open. The screenshots show the workspace on a fresh installation of the main branch.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/brand/autopilot.png">
  <img src="docs/brand/overview.png" alt="Business Acquisition Engine displaying the local workspace and module navigation">
</picture>

[Overview in light mode](docs/brand/overview.png) · [Autopilot in dark mode](docs/brand/autopilot.png)

## How it works

| Workspace | What you can do |
| --- | --- |
| Businesses | Import CSV or JSON, check duplicates and record sources. |
| Intelligence | Check permitted websites and review the evidence behind each finding. |
| Lead intelligence | Prioritise opportunities and match services to verified needs. |
| Sales CRM | Assign leads, manage consent and track follow-ups. |
| Document Studio | Prepare proposals, quotations and editable outreach drafts for review. |
| Autopilot | Preview a workflow, schedule local tasks and inspect retries. |
| Finance | Approve invoices, reconcile verified receipts and review cash flow in ZAR. |

## Get started

For a terminal-free installation, open [GitHub prereleases](https://github.com/khodingtech/BAE-Business-Acquisition-Engine/releases) and select **BAE-Setup.exe** or extract **BAE-Portable.zip** and run **BAE.exe**. See the [desktop guide](WINDOWS.md) for verification, protected data storage and troubleshooting. Only use a build with passing [desktop verification](https://github.com/khodingtech/BAE-Business-Acquisition-Engine/actions/workflows/desktop.yml). For an existing installation, [back up the database](RECOVERY_GUIDE.md) before upgrading. The default database is stored in <code>data/local.db</code>.

[Founder acceptance](FOUNDER_ACCEPTANCE.md) · [Testing](TESTING.md) · [Privacy](PRIVACY.md) · [Architecture](ARCHITECTURE.md) · [Known limitations](LIMITATIONS.md)

**Topics** · [CRM](https://github.com/topics/crm) · [Local-first](https://github.com/topics/local-first) · [Sales pipeline](https://github.com/topics/sales-pipeline) · [Workflow automation](https://github.com/topics/workflow-automation) · [Invoicing](https://github.com/topics/invoicing) · [South Africa](https://github.com/topics/south-africa)

<details>
<summary><strong>Module guides and Windows verification commands</strong></summary>

## Business discovery

Open Businesses to register records, preview UTF-8 imports and schedule permission-based discovery. Select records to export a CSV, assign categories or set review dates. See [discovery operations](USER_GUIDE.md) and [privacy boundaries](PRIVACY.md). Before upgrading an existing installation, stop the server and follow [backup instructions](DATABASE.md). Startup upgrades the database to revision 009. Use the new version in a separate folder if testing with a copy.

## Business intelligence

Open Intelligence to run or schedule permission-based audits, inspect evidence, associate comparable businesses and export reports. Review [scope and scoring](USER_GUIDE.md) before use. The optional offline layout check requires Playwright Chromium. Set up Chromium before running the full suite. No live websites are needed to run the tests.

## Lead intelligence

Use Lead intelligence to review the priority queue, inspect evidence and record eligibility decisions. Configure services and weights, preview a package and save an estimate before preparing a proposal. Daily briefing supports local scheduling, printing and CSV. This workspace uses internal decisions and actual stored records. It never sends outreach. See [the scoring and valuation guide](USER_GUIDE.md) and [benchmark instructions](TESTING.md).

## Local verification

The project includes a Windows startup check and an isolated benchmark. Run .\.venv\Scripts\python.exe -m scripts.benchmark after installation. See [current evidence and release gates](DEVELOPMENT_STATUS.md) before treating this as a verified Windows build.

### Windows 11 PowerShell

Use a private checkout of the repository. From the folder containing pyproject.toml, use Node 24 LTS with npm and Astral uv. Run the following commands individually and stop on any error. These tests use temporary data.

~~~powershell
node --version
uv --version
.\scripts\install.ps1
uv lock --check
uv pip check
npm.cmd --prefix frontend ls
npm.cmd --prefix frontend audit
.\.venv\Scripts\playwright.exe install chromium
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe tests\browser.py
~~~

For a clean startup test use a separate database. Keep this PowerShell window open.

~~~powershell
$env:KH_DB = "data\verify-$([guid]::NewGuid()).db"
.\scripts\start.ps1
~~~

In a second PowerShell window, before registration, verify that setup returns True and the page returns 200.

~~~powershell
Invoke-RestMethod http://127.0.0.1:8000/setup
(Invoke-WebRequest http://127.0.0.1:8000/ -UseBasicParsing).StatusCode
Start-Process http://127.0.0.1:8000/
~~~

Register a temporary account and enter a synthetic record. In the first window press Ctrl+C, run the following commands and sign in again. Confirm the same record appears. The database check should print 009, ok and an empty list.

~~~powershell
.\.venv\Scripts\python.exe -c "import os,sqlite3; db=sqlite3.connect(os.environ['KH_DB']); print(db.execute('select version_num from alembic_version').fetchone(), db.execute('pragma integrity_check').fetchone(), db.execute('pragma foreign_key_check').fetchall()); db.close()"
.\scripts\start.ps1
~~~

For ordinary startup stop the test server, open a fresh PowerShell window from the project root and run .\scripts\start.ps1 without the temporary KH_DB setting. Keep test and operational records separate. No paid service or API key is needed.

## Sales CRM

The existing owner signs in with the employee field blank. Open Sales CRM to assign records, manage pipeline stages, record public contacts and consent, schedule internal tasks, review commercial terms and onboard clients. Team and role management are owner-only. Employees use the Sales CRM workspace with permissions checked by the backend. See [operating steps](USER_GUIDE.md), [local access boundaries](SECURITY.md) and [upgrade instructions](DATABASE.md). Keep the server on loopback.

## Document Studio

Open Document Studio → Branding as the owner. Configure only verified public information. In New document select a business and format, generate a draft, edit and preview a new version, then request review. Use the Vault for version history and PDF, printable HTML or text. Only record actual authorised delivery. No email, messaging, signature or payment service is connected.

See the [operator guide](USER_GUIDE.md), [security boundaries](SECURITY.md), [document backup](DATABASE.md) and [candidate validation procedure](docs/REAL_VALIDATION.md). Use the dedicated studio for commercial versions. Earlier business-profile documents remain separate.

## Autopilot

Sign in as owner and open Autopilot → Library → Business Acquisition Autopilot. Start with a single verified business ID and use Dry run before saving. Activate explicitly, then choose Run now. Review the exact site permission, qualified package, document versions and internal task in Runs. Nothing is sent. See [workflow operations](AUTOMATIONS.md), [backup procedure](DATABASE.md) and [controlled validation](docs/REAL_VALIDATION.md). One local application instance must remain running for schedules.

## Capital

Open Finance → Invoices to start with an accepted Studio quotation or enter line items. Submit, approve and record actual delivery in separate steps. Payments require verification before they change Capital cash flow. Earlier invoices remain in the historical ledger. Only Capital records new transactions.

[Operator instructions](USER_GUIDE.md) · [Financial controls](SECURITY.md) · [Recurring drafts](AUTOMATIONS.md) · [Benchmark and verification](TESTING.md). Development use only. Management reports are unaudited. Feature development freezes at v0.8.0.

</details>

<!-- KHODING-CORPORATE-FOOTER:BEGIN -->
---

<p align="center">
  <a href="https://github.com/khodingtech"><img src="docs/brand/khoding-technologies.webp" width="320" alt="Khoding Technologies official corporate logo"></a>
</p>

<p align="center">
  <strong>Khoding Technologies</strong><br>
  South Africa
</p>

<p align="center">
  <strong>Contact &amp; enquiries</strong><br>
  <a href="mailto:khodingtechnologies@outlook.com">khodingtechnologies@outlook.com</a><br>
  <a href="tel:+27680813261">Call +27 68 081 3261</a> · <a href="https://wa.me/27680813261">WhatsApp</a><br>
  <a href="https://github.com/khodingtech">@khodingtech on GitHub</a><br>
  <a href="https://github.com/khodingtech?tab=repositories">Product portfolio</a> · <a href="LICENSE">Proprietary — all rights reserved</a>
</p>

<p align="center"><sub>Corporate identity: Khoding Technologies. The project is governed by its linked license; third-party materials retain their respective terms.</sub></p>
<!-- KHODING-CORPORATE-FOOTER:END -->
