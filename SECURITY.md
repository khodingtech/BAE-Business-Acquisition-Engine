# Trust boundary

Use one trusted OS account and one loopback process. The first caller can register the owner. Argon2 hashes the password. Only a digest of the random bearer token persists. Login replaces existing access and sessions expire after eight hours. Six failed attempts within one minute throttle further login attempts in this process. Same-origin requests only. SQL values use bound parameters.

Never expose the port. Database files, exported PDFs and backups are plaintext. Use Windows folder permissions and disk encryption. No owner password recovery, remote access or independent penetration review. Keep secrets out of notes, website paths, uploads and issue reports. Report security problems privately to the owner.

## 0.1.1 dependency review

[CVE record](https://www.cve.org/CVERecord?id=CVE-2026-137940) lists Pillow below 13.1.0. [GitHub](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) lists versions through 13.0.0 with no patched version. [OSV](https://osv.dev/vulnerability/GHSA-rr9w-vmjp-9cg9) maps the same ID. [PyPI](https://pypi.org/pypi/pillow/13.0.0/json) flags 13.0.0. At review the latest published release was 13.0.0. A uv targeted upgrade dry run found no update.

The complete installed reverse chain is khoding → ReportLab 5.2.0 → Pillow 13.0.0. ReportLab metadata requires pillow>=13.0.0. Removing it breaks supported dependency resolution. Dropping ReportLab would require replacing and revalidating the required PDF engine. No downgrade, exclusion or advisory suppression applied.

The crash requires integer ImageMath division or modulo on particular pixel values. Neither project nor installed ReportLab code referenced ImageMath during review. Documents render escaped text, no upload is decoded as an image, and the PDF test rejects unexpected image reads. Do not introduce image processing without reassessment. An affected library remains installed. Before production recheck PyPI, upgrade to a compatible fixed release, run pip-audit and regression tests, or obtain explicit founder risk acceptance if still unresolved. Development approval does not cover production.

## Discovery boundaries

Only configure endpoints with explicit permission. Use stable public HTTPS URLs with no embedded secrets. DNS addresses are checked again at execution, pinned to a public IPv4 address with the original TLS hostname, with redirects disabled. Feed responses must be uncompressed CSV or JSON within the size cap. Never put private contact information or token-bearing URLs into source labels or permission notes. A supplier can change its data after registration. Review imported information before any use. Exported spreadsheets remain confidential even with formula escaping.

## 0.3.0 advisory and PDF decision

A fresh pip-audit of the locked environment still reported Pillow 13.0.0, CVE-2026-137940. The PyPI release metadata lists GHSA-rr9w-vmjp-9cg9 with no fix version. A targeted uv resolution found no newer compatible release. npm audit reported zero known issues. The new reports consume escaped text. Image checks inspect HTTP status and media type without Pillow decoding. Mobile measurement strips resource URLs and does not call ImageMath.

Reviewed release metadata and licences on PyPI before retaining [ReportLab 5.2.0](https://pypi.org/project/reportlab/5.2.0/) (BSD, Pillow >=13). [fpdf2 2.9.0](https://pypi.org/project/fpdf2/2.9.0/) (LGPL-3.0-only) and [WeasyPrint 70.0](https://pypi.org/project/weasyprint/70.0/) (BSD) both require Pillow. [pydyf 0.13.0](https://pypi.org/project/pydyf/0.13.0/) (BSD) lists Pillow only for tests. Its low-level PDF writer does not provide the current paragraph, style, wrapping and pagination layer. [pypdf 7.4.2](https://pypi.org/project/pypdf/7.4.2/) (BSD-3-Clause) also lacks a direct replacement for that layout layer. No alternative was installed or certified secure. Replacing the renderer requires separate output-parity and security testing. The advisory remains visible and requires a fix or explicit founder acceptance before production.

## Audit reader and browser

Only use permitted sites. The standard-port reader validates DNS and pins a public IPv4 address on every network request, maintaining Host, TLS hostname and normal trust verification. No query strings, userinfo, non-HTTP schemes, automatic redirect following, cross-host redirects or HTTPS downgrades. HTTP registrations can also check same-host HTTPS. A redirect chain is limited to three hops. Reads are serial. One audit allows at most twelve requests, one link level and zero to three links and images each (two by default). No logins, form posts, CAPTCHA solving or probing.

The reader checks robots.txt per origin. A missing policy (404/410) permits sampling subject to prior consent. Unsupported wildcard exclusions and unusable policy responses stop that branch. Standard library policy parsing is intentionally conservative but cannot interpret platform terms. Use the stricter operator or site limit, and do not queue when required restrictions cannot be represented. Default spacing is one second, configurable to ten. No new read after 401, 403, 429 or 503 in the same audit. Network operations use five-second timeouts, 512000 bytes per uncompressed 200 response and a ten-second elapsed transfer check. The start of each request checks a 60-second budget. Blocking DNS and in-flight work may extend elapsed time.

Optional mobile rendering uses one disposable subprocess and sandboxed browser, offline context, blocked routes, disabled page JavaScript, restrictive content policy and sanitised DOM. Limits are 180000 input bytes, 2000 elements, a 20-second supervisory timer and 768 MiB sampled process-tree RSS threshold. Sampling is not an OS hard memory cap. Over-budget or unavailable browsers yield failed evidence and no automatic negative recommendation. The browser sandbox must be available.

## Day 4 development review

The same authenticated local owner controls configuration, reviews, commercial exports and pricing. The API records rule changes, catalogue versions, decisions, exports and signed outcomes locally. Do not use shared accounts. The commercial workspace creates no new external connections or image processing paths. The dependency audit still flags CVE-2026-137940 through ReportLab and Pillow 13.0.0. No fix identified in the checked compatible releases. No suppression, downgrade or new dependency. Production security approval remains outstanding.

## Day 5 · Employee security boundary

Run one local instance under a trusted OS account. Anyone with filesystem access to the database or backups can bypass application permissions. Remote multi-user access needs a separate design for hosting, authentication, transport security, operations and privacy. Never expose this server or share a tunnel.

Owner ID 1 remains separate from editable employees. Only the owner manages staff, role permissions, custom stages, erasure and suppression release. Employee sessions cannot call the legacy owner-only API. The sales router authenticates and checks permissions inside its database transaction. Employee passwords use Argon2. Activation and owner-assisted reset require a private temporary password and first-login replacement. Changing account settings or grants revokes affected sessions. There is one active token per account. Password changes and logout revoke it. Snapshot copies remove session tokens. No external invitations or automated recovery emails.

| Role | Default scope and capabilities |
|---|---|
| Owner | All workspaces and security settings |
| Administrator | All CRM records, assignments, tasks, approvals, onboarding, reporting |
| Sales | Assigned records, selling, contacts, activities, offers and tasks |
| Researcher | Assigned research, contacts and tasks |
| Finance | All CRM records, prices, approval, financial data and sales reports |
| Observer | Assigned read-only summaries |

The all grant expands business visibility. Assigned opportunities and managed clients are otherwise scoped to the employee. Task assignment grants access to the assigned work item independently of business access. Use non-sensitive task titles. The assign grant enables delegation. Reports require all, finance and reports. Prices exposes commercial terms. Approve permits decisions. Onboard permits conversion with sell and permits client administration. Only grant compatible combinations. The owner is responsible for role design and independent review of documentary evidence. The application cannot verify the authenticity of an acceptance reference.

Day 5 pip-audit flagged Pillow 13.0.0 CVE-2026-137940. Targeted uv dry run found no lockfile change. npm audit found zero known issues. Production security acceptance remains open.

## Day 6 · Documents

Repeated the installed Python dependency audit and checked [PyPI](https://pypi.org/pypi/pillow/13.0.0/json) and [GitHub advisory GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9). Pillow 13.0.0 is still flagged for CVE-2026-137940 with no fixed version listed. A targeted uv dry run made no lock change. npm audit reported zero known issues. No security exception has been granted.

The earlier PDF paths escape text. Studio uses literal canvas strings and bounded drawing primitives. Only a base64-encoded, uncompressed 24-bit BMP with BITMAPINFOHEADER and exact pixel payload up to 96 by 64 is accepted. File paths, remote URLs, SVG, embedded scripts and general image decoders are unnecessary. The renderer draws validated colour spans and never calls Pillow for uploads. Studio HTML escapes literal content and forbids external resources. Templates are data, never executable expressions. Limits include 16,000 body characters, 400 input lines, 40 quotation rows and a 40-page PDF ceiling. A single rendering slot and a transaction keep generation serial. Numeric IDs determine filenames.

Studio requires pricing plus sales or approval grants and current business access. Writing requires sales. Approval requires the assigned reviewer and approval privileges. Communication access also requires sales. Only the owner configures branding and guidance. Prior editions are immutable and superseded on edit. The checksum detects snapshot corruption, not malicious modification by a database administrator. Keep the SQLite file and all exports on encrypted storage with restricted OS access. There is no secret store for bank details. Never use form fields for confidential financial credentials.

## Autopilot review

Only the authenticated local owner can manage or approve workflows. Workers resolve the stored owner identity again and require an active account. Imported definitions cannot provide identities or code. Website permission, CRM mutation and task gates remain mandatory. Digests cover the saved version and current business, permissions, pricing, service and document inputs. Approvals cannot issue documents or send messages. Keep review reasons free of secrets and personal information. Backups contain private data and password hashes. Use OS encryption and restrict the backups directory.

Day 7 pip-audit still reports CVE-2026-137940 on Pillow 13.0.0. A dry-run Pillow upgrade found no lockfile change. npm audit reported zero advisories. No image processing path was added. Production security acceptance remains open.

## Capital

Capital requires both all and finance on the authenticated local employee. This grants agency-wide access. Staff with assigned-record access alone cannot use Capital. Existing CRM scoped views retain their record checks. No new grants are automatically added to employees. Only the owner assigns grants. Configure prepare_invoice, approve_invoice, record_payment, verify_payment, record_expense, approve_expense, correct_finance, profitability, export_finance and budgets separately. Correction approval requires approve_invoice plus correct_finance. Opening cash is owner-only. Autopilot revalidates the active owner. The ordinary payment endpoint refuses Capital documents. Each allocation checks the business on both sides. Review roles periodically. Separate duties operationally where possible, since the same authorised owner can prepare and approve.

The Day 8 [GitHub advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) still lists Pillow through 13.0.0 and no patched release. pip-audit confirms CVE-2026-137940. A targeted uv lock dry run found no newer resolution. npm audit reported zero known vulnerabilities. The ReportLab 5.2.0 dependency remains installed. Capital reuses Studio's bounded text and validated BMP rectangle rendering. It does not invoke ImageMath arithmetic. This limits the identified exposure without eliminating the dependency risk. No waiver, downgrade or suppression. Keep production security approval open.

## Fortress review · SEC-01 remains open

[GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9), [OSV](https://osv.dev/vulnerability/GHSA-rr9w-vmjp-9cg9) and [PyPI](https://pypi.org/project/pillow/) were checked. ReportLab 5.2.0 requires Pillow. Locked 13.0.0 was the latest found and affected by CVE-2026-137940. No fixed version reported. No downgrade. ImageMath integer TIFF division or modulo can crash the process. No ImageMath calls found in application or ReportLab Python sources. Current bounded text and validated BMP rendering avoid that path. Exposure could change with dependencies or new image handling. Removing ReportLab breaks current PDF exports and replacement requires full parity checks.

The Python audit prints the finding and flags a production block. Engineering CI permits this single known result while other findings and scanner failures fail verification. Recheck before release. No risk acceptance granted. Protect plaintext files per [recovery instructions](RECOVERY_GUIDE.md).

## Genesis review

GitHub Advisory Database and OSV again list GHSA-rr9w-vmjp-9cg9 through 13.0.0 with no published fixed version found. PyPI lists the CVE and ReportLab requires Pillow >=13.0.0. A targeted resolver dry run changed neither dependency. The Python audit reported one finding. Keep untrusted image processing disabled and preserve the current constrained rendering path. Do not introduce ImageMath or accept arbitrary image formats. Recheck the advisory, lock, document pagination, totals, exports and malformed assets before replacing or upgrading either package. No production risk acceptance.

Recommend requiring Windows Verify and review for main, restricting tag creation and force pushes, enabling available free secret alerts and keeping the repository private where appropriate. Confirm ownership and review third-party redistribution terms before distributing the product. No repository visibility or licence changes are part of this candidate.

## Desktop candidate
ReportLab 5.2.0 still requires Pillow 13.0.0 or later. GitHub Advisory Database, OSV and PyPI still report CVE-2026-137940, affected through 13.0.0 with no available patched release found. The constrained PDF paths avoid ImageMath. This does not establish absence of risk. Keep SEC-01 blocked and rerun the full export suite after remediation. This evaluation build has no trusted Authenticode signature. Do not bypass SmartScreen, install DLLs from download sites or disable protections. The per-user workspace inherits account folder ACLs. Use BitLocker or available device encryption. The loopback interface is reachable from local processes. Only use a trusted single-user computer and create the owner immediately. Do not expose a port or enable remote browser debugging.

## Desktop RC2 · SEC-01 remediation

This section supersedes the Pillow status for RC2 only. On 1 January 2027 GitHub Advisory Database, OSV and PyPI still showed no patched version for CVE-2026-137940. RC2 removes ReportLab and Pillow from the locked dependency graph. It uses BSD-3-Clause pypdf 7.4.2 without image extras to write A4 pages with built-in fonts, hex-encoded literal text and bounded colour rectangles for validated BMP spans. No executable templates, remote images or imported customer PDFs are used. Dependency auditing now fails on any reported finding. Desktop assembly also rejects either retired package. A clean installation is required. Existing installations and historical releases are unchanged. This remediation does not grant general production security approval.

The optional migration check is for trusted local backups only. It never starts the scheduler or modifies the selected source file. The PC check uses a separate temporary database. Redacted check reports are diagnostic evidence and are not cryptographically signed attestations.
