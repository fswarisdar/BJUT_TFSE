# Product vision

## Problem and product

The G3 Inter-Library Loan Mini-Hub helps readers request a partner library's books and lets staff track approval, transport, pickup, local circulation and return to the owning library. It gives the participating libraries one request identifier and a persistent progress history.

For readers and library staff who need a clear cross-library borrowing workflow, the Mini-Hub is a small Python web application that links catalogue copies, requests and physical movements. Its course contribution is a working lifecycle with explicit authorization, policy rules, automated tests and a safety argument for no duplicate outbound shipment.

## Users and scope

Readers search, apply, join a waitlist and view only their own requests and notices. Lender staff approve and ship. Pickup staff receive and handle local loans and returns. Lender staff confirm the physical return. A system administrator registers shared data and library accounts.

Included capabilities are catalogue/user registration, search, approvals, shipments, receipt, borrowing, overdue fees, waitlists, in-app notices, staff summaries, validation and SQLite persistence. Notifications are simulated inside the application.

Out of scope: real courier integration, external SMS/email delivery, online payment, campus single sign-on, live partner-library catalogue synchronization and distributed deployment. G3 focuses on inter-library movement; equipment checkout, licence allocation and a dedicated analytics console belong to the other course themes.

## Success criteria

| Criterion | Measure | Evidence status |
|---|---|---|
| Correct core flow | One approved request completes ship, receive, lend, local return and partner return | Automated flow test available |
| Shipment safety | Outbound records per request never exceed one in sequential and concurrent tests | Dedicated tests available |
| Authorization | Reader cannot mutate staff operations or read another reader's private record | Service and HTTP tests available |
| Recovery | A persisted in-transit request can be reopened and received | Dedicated test available |
| Installation | Fresh source checkout can generate a usable synthetic demo without an existing DB | Seed test and CLI available |
| Search performance | p95 HTTP search response within 2 seconds over 1,000 title/copy records | Measured p95 50.747 ms over 40 requests |

Test results and environment are recorded in [verification](evidence/verification.md). The [search benchmark](evidence/search-performance.json) measures local HTTP search, response transfer and client JSON decoding, with five warm-up requests.

## Responsibility

A owns application/catalogue work, B owns transport/notifications, C owns circulation/policy/reports. Shared documents, tests and review are team responsibilities.
