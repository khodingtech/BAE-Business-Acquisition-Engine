# 0.9.2-rc.1 engineering candidate

Desktop testing requires the additional Windows checklist in WINDOWS.md. Production is blocked. Record reviewer, date, exact commit and evidence for each open gate. A passing build cannot grant release approval.

| Gate | Priority | Status and next check |
|---|---|---|
| FIN-01 | P0 | Engineering checks passed. Compare actual pre-upgrade ledger IDs and historical balances on a protected copy before cutover. |
| FIN-02 | P0 | Synthetic reconciliation passed. Require zero unexplained difference on the founder copy. |
| PERM-01 | P0 | Shared eligibility regression checks passed. Review consent sources and access grants before use. |
| SEC-01 | P0 | Open Pillow advisory. Require verified fix or separate documented founder decision. |
| DATA-01 | P0 | Open until Windows access restrictions, disk protection and independent restore are verified. |
| AUTO-01 | P1 | 3,600.67 seconds passed with 290 distinct completions and verified restore. Target hardware and overnight testing remain open. |
| VAL-01 | P0 | Founder Windows 11 acceptance pending. |
| VAL-02 | P0 | Permitted real business validation pending. |
| QA-01 | P0 | Check Windows Verify on the exact SHA. Principal screens reviewed. Founder walkthrough pending. |
| Founder release approval | P0 | Withheld. No v1 release. |

P2 follow-up includes broader viewport and assistive technology coverage. See [findings](AUDIT_FINDINGS.md).
