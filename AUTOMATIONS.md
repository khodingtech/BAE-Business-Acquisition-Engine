# Local automation

Use the business profile to schedule a one-time Reminder or Score. Time inputs use Africa/Johannesburg. APScheduler checks the SQLite queue every second. One worker atomically claims a due PENDING row as RUNNING. A second transaction records both local activity and COMPLETED. On a crash before commit the entire second transaction rolls back. Startup requeues RUNNING rows. Requests carry a unique key, reused retries of the same key do not insert another job. A fresh key is a separate job.

Pending jobs can be cancelled. Task exceptions trigger two bounded retries with two and four second delays before FAILED. Review failed jobs and schedule a new one if appropriate. A persistent storage failure can require restarting after fixing disk access. Do not run multiple servers.

## Future adapter

An optional SALT adapter could accept execute(job_id, request_key, kind, payload) and return status, evidence and an external receipt. Require explicit approval for external effects. Reconcile an uncertain receipt by request key before retry. No such adapter, inbox access, message delivery or external worker is installed.

## Discovery

In Businesses expand Permitted public feeds. Supply a permitted HTTPS endpoint serving UTF-8 text/csv or application/json and document permission. No logins, API tokens, query strings, compressed content or redirects. Schedule one Johannesburg time per source. The app rechecks public IPv4 resolution and pins the network address. A source has at least 60 seconds between fetch attempts. Honour any stricter publisher limits yourself.

The job fetches outside the write transaction. Insertion, history and completion commit together. Crash recovery can repeat an idempotent GET. Network, permission and malformed file failures require manual review and a fresh schedule. Do not retry rate limits until the publisher permits it. Duplicate rows are skipped. No personal directories or outbound messages.

## Audits

One process-wide lock serialises website audits, including the optional Chromium worker. Scheduled runs use the persistent queue. Immediate profile audits run synchronously. Recovery converts interrupted immediate runs to queued work and requeues interrupted scheduled work. Restart may repeat permitted reads. Results, scores, recommendations and completion commit in one transaction. An active business cannot receive another audit until the first completes or is cancelled. Changed website registrations invalidate queued work.

Progress is a request-budget indicator, not a time prediction. Cancellation is cooperative between reads and at the final transaction. In-flight operations can finish before cleanup. Timeout retries on the initial queued request are configurable from zero to two, with 30 and 60 second delays. Failed secondary checks produce partial evidence. A completed queue item may point to a PARTIAL audit. Consult its execution log and findings.

## Lead refresh and briefing

Daily briefing schedules either job once or every day at the selected Johannesburg time. The same local queue commits the result, completion and next occurrence together. Missed days coalesce to one catch-up run followed by the next future occurrence. Cancellation of the pending occurrence stops recurrence. A terminal failure requires rescheduling. No messages are generated or delivered. An additional minute-based maintenance pass checks dirty and ageing lead snapshots. Manual profile review recalculates immediately. Score writes never enqueue another score.

## Sales tasks

A due work item has a persistent Task job. Completion of that job marks an internal reminder. Only an explicit operator action completes the task. A repeat creates one successor on completion, skipping missed intervals. Dependency completion is required to start or finish dependent work. Rescheduling replaces pending reminders. Consent restrictions and closure block linked follow-ups. Review and resume manually after restoring eligibility. Tasks do not send messages.

Use Daily briefing in Lead intelligence to schedule the existing Briefing job. Its owner-only archive also captures employee summaries and sales performance. Sales CRM → Briefing displays current scoped IDs including overdue items, stale open opportunities after 14 days without recorded CRM events, and renewals due within 30 days. Offer review tasks fall on the expiry date. Set proposal expiry tasks manually. Nothing runs while the server is offline. Restart requeues interrupted jobs and processes due work.

## Day 6 · Document jobs

New document accepts optional Johannesburg scheduling for automatic proposal, quotation and onboarding drafts. Requests use the persistent SQLite job queue and unique keys. On execution, author status, grants and opportunity assignment are checked again. Preparation, version insertion, result linkage and completion commit together. Interrupted work is requeued. Local failures use the existing finite retry policy. Check Automations as owner for failures. A scheduled draft uses the live inputs at execution.

Approval requests create one internal CRM review task per edition, due after 24 hours. A decision closes that reminder and replacement versions cancel obsolete reminders. Expiration uses Johannesburg end-of-day validity, a durable job and lazy status checks. An expired draft requires a new valid date. Schedule follow-up work separately in Sales CRM subject to consent restrictions. Export failures require an explicit retry. No jobs send, issue or accept documents. Offline work resumes only after startup.

## Day 7 · Owner workflows

The original queue remains available in Automations. Autopilot adds multi-step workflows to that queue. Start with A30 for a local health check. In Library choose a template, edit the definition, dry run, save inactive and activate. History opens older versions for copying. Editing creates another inactive version once earlier work is closed. JSON contains declarative workflow fields and optional local IDs. Inspect imported filters and every step before activation. No executable expressions, URLs or credentials are needed in definitions.

Use the business IDs from Businesses. A blank selection uses the first matching records by ID, up to 10 by default or 50 maximum. Conditions are evaluated again at dispatch. A step can require successful completion of numbered earlier steps on the same record. Failures can stop, skip a record, allow independent steps, or request review. The master uses a linear dependency chain. Inspect skipped steps even on a completed run.

### Business Acquisition Autopilot

1. Manually register or import verified records in Businesses. Choose the master template, set IDs and check the dry run. It reads the last stored state and makes no site requests or operational changes.
2. A03 checks stored identity fields. A02 reports duplicate website evidence. A05 skips missing or duplicate targets. Confirm documented permission for each exact URL before the bounded static Intelligence audit. Findings stay in Intelligence. Failed reads require review. Never authorise a target from its name alone.
3. A08–A11 use the existing scoring, qualification, matching and package valuation calculation. Ready waits for current evidence, accepted service decisions, an eligible package and permitted contact. Use Lead intelligence to review those inputs, then return to the checkpoint. Skip an ineligible record instead of manufacturing evidence.
4. A12 requires owner approval to advance an eligible early CRM opportunity or update its estimate. A13 and A14 save proposal and quotation drafts. Review their exact editions in Studio. Approve the Review checkpoint to proceed, then confirm A18 to create one internal sales task. Studio approval, issue, customer acceptance and payment remain separate. There is no sending adapter.
5. Open Runs for business outcomes, attempts, reasons and event history. Review attention states in the queue filter. A changed approval fingerprint requires fresh review. Deactivation pauses runnable work. Reactivate then resume paused runs individually. Stop cancels unfinished workflows and suspends the shared worker. Pending legacy jobs stay queued. Restarting dispatch does not undo cancellations.

### Registry coverage

| Available templates | Scope |
|---|---|
| A02, A03, A05 | Duplicate indicator, stored identity and bounded website analysis |
| A07–A14 | Evidence freshness, lead calculations, CRM estimate and two Studio drafts |
| A17, A18 | Consent-checked follow-up and internal review task with owner gate |
| A19, A20, A22, A23 | Pending approval count, recent offer states, renewal date, Studio expiry |
| A25, A26, A27 | Client progress draft, opportunity briefing, employee briefing counts |
| A28, A30 | Verified SQLite snapshot and database quick check with process memory |

Ready and Review are workflow checkpoints. A01 remains in the existing permitted feed and import tools. A04 and A06 use the combined A05 checks. A15 and A16 remain manual Studio actions. A21 stays with approved CRM conversion. A24 stays in peer comparison. A29 runs during startup only. These eight codes are unavailable as standalone templates. See the Day 8 financial templates below. Automatic external delivery remains excluded.

### Timing and safety

Choose Manual, Schedule or a named business event. Schedule start and end use local wall time, Africa/Johannesburg by default. Once, hourly, daily, weekly and monthly recurrence support intervals. Hours restrict execution to weekdays 08:00 through 16:59. Skip ignores slots over 60 seconds late. Once considers the latest slot. Catch up considers at most the latest three. Out-of-window event signals are consumed. A manual Run now also respects execution windows. Local time changes can move or collapse a slot. Review schedules after changing timezones.

The worker advances one checkpoint per tick when idle. Workflow timeout includes elapsed waits after first dispatch. Step budgets are checked at safe boundaries. Network I/O and snapshot writes may finish before cancellation takes effect. Automatic retries cover transient storage and timeout errors with increasing delays capped at 120 seconds. Website failures need review. A failed step can be retried manually once per current run version with a reason. A new run is a separate intention and may create another draft.

Settings limit open workflow runs, events consumed per tick, memory and website cooldown. Memory samples use backend RSS and host available memory. They are admission controls, not OS quotas. Dashboard polling is five seconds while visible. Notifications are local. Review retention notices, free space and previous snapshots manually. Never remove the only verified copy.

## Day 8 · Capital templates

Use the owner account. Choose a template, check its dry run, save inactive, then activate. These are system actions and run alone manually or on the existing scheduler. Dry runs describe the action without producing a financial calculation or writing operational records.

| Code | Local effect |
|---|---|
| F01 | Prepare recurring invoice drafts for up to ten due contracts, one period each |
| F02 / F03 | Internal notices for invoices due today / overdue |
| F04 | Review unverified claims and available funds |
| F05 | Review unbudgeted or over-budget categories this month |
| F06 | Review pending expenses |
| F07 | Save previous calendar month finance overview |
| F08 | Save month-to-date executive briefing |

Create a plan in Finance → Recurring only after documented acceptance and active onboarding. Set a first-of-month date, inclusive end within renewal, monthly fee, optional initial fee and interval in months. Each covered calendar month counts as a whole month, including the end month. Check the contract for partial periods before configuring. F01 advances the period cursor with the draft and checkpoint. Run it again for another missed period. Pause or end a plan to stop billing. Amend by ending it and entering new documented terms for unbilled months. Check earlier drafts first. Ended plans cannot issue their unissued drafts. Cancel those drafts explicitly before replacing them.

Monitoring creates up to 100 distinct local notices per template per day. Saved reports are first-run snapshots keyed by template and period end, available under Finance → Saved reports. Use live reports for subsequent corrections. F01 cannot approve or issue invoices. No financial action can send reminders, pay suppliers, charge customers or move money.
