# 0.9.0 engineering candidate

Production is blocked. Record reviewer, date, exact commit and evidence for each open gate. A passing build cannot grant release approval.

| Gate | Priority | Status and next check |
|---|---|---|
| FIN-01 | P0 | Engineering checks passed. Compare actual pre-upgrade ledger IDs and historical balances on a protected copy before cutover. |
| FIN-02 | P0 | Synthetic reconciliation passed. Require zero unexplained difference on the founder copy. |
| PERM-01 | P0 | Shared eligibility regression checks passed. Review consent sources and access grants before use. |
| SEC-01 | P0 | Open Pillow advisory. Require verified fix or separate documented founder decision. |
| DATA-01 | P0 | Open until Windows access restrictions, disk protection and independent restore are verified. |
| AUTO-01 | P1 | Bounded soak passed. Repeat with longer runtime, missed schedules and normal backup retention on target hardware. |
| VAL-01 | P0 | Founder Windows 11 acceptance pending. |
| VAL-02 | P0 | Permitted real business validation pending. |
| QA-01 | P0 | Local integration passed. Confirm Windows Verify on candidate SHA and complete manual usability pass. |
| Founder release approval | P0 | Withheld. No v1 release. |

P2 follow-up includes broader viewport and assistive technology coverage. See [findings](AUDIT_FINDINGS.md).
