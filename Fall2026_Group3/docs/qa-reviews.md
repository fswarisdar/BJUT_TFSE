# Quality assurance and review log

## Inspection scope

Inspection date: 2026-12-13. The review covers requirements, state transitions, authorization, persistence, test evidence and repository packaging. Codex assisted the inspection and preparation of corrections. A/B/C review assignments follow the procedure below.

## Findings and disposition

| ID | Finding | Correction | Verification |
|---|---|---|---|
| QR01 | Backup test applied POSIX mode semantics on Windows | Scope the permission-bit assertion to POSIX and retain restore/data assertions on all platforms | Backup regression passes |
| QR02 | Concurrency test covered copy contention between different requests | Add two independent attempts on the same request | One success, one conflict and one shipment |
| QR03 | Reopen tests covered applications and queues | Add in-transit shipment reopening followed by receipt | Tracking/copy persist and receipt succeeds |
| QR04 | Demo instructions depended on an ignored binary database | Add `ill_hub.demo` and source-only initialization | Seed test and HTTP startup check pass |
| QR05 | Ignore rules omitted local database/log patterns | Add SQLite/log/cache/environment exclusions | Source archive inventory checked |
| QR06 | Receipt needed direct rollback and deduplication evidence | Add repeated receipt and injected notification failure tests | First receipt preserved; failed transaction fully rolled back |
| QR07 | Engineering chapters and course trace needed a common structure | Add the document pack and requirement/test mapping | Thirteen chapters and local links checked |
| QR08 | Search target needed a repeatable measurement | Add a local HTTP benchmark and recorded dataset parameters | p95 50.747 ms over 1,000 results and 40 requests |

Command results are in [verification](evidence/verification.md). Permission configuration is described in [security-privacy](security-privacy.md).

## FTR procedure

Assign the producer to the affected module owner, a different review leader, and a recorder. Review SRS/state rules, the relevant implementation and tests. Record issue ID, severity, location, explanation, owner and resolution evidence. Record the meeting date, reviewer aliases and disposition of each item with the PR or issue log.

## Quality gate

The merge gate consists of passing pytest/Ruff checks, updated requirements and documents, and one peer review. Use the GitHub workflow and branch-protection policy described in [devops](devops.md).
