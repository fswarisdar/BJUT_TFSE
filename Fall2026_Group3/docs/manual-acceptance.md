# Manual acceptance procedure

## Preconditions

Generate a fresh synthetic database with `python -m ill_hub.demo --db acceptance.sqlite3` and start `python -m ill_hub.web --db acceptance.sqlite3 --port 8000`. Use an unused filename and port. Keep this DB separate from any real records. Accounts are listed in README.

Run the following checks on the release candidate and capture the outcomes with its revision identifier.

## End-to-end web flow

| Step | Actor and action | Expected result |
|---|---|---|
| 1 | Reader logs in with a wrong password, then valid `reader` credentials | Wrong password refused; valid login exposes reader views |
| 2 | Reader searches for 软件工程 and expands the catalogue entry | Owner/copy availability visible; initial application #1 visible in own progress |
| 3 | `lender_demo` logs in, opens 流转工作台 / 待发运 / application #1 | Approved application and ship action visible |
| 4 | Record barcode `ILL-B-001` and tracking `DEMO-001` | Status becomes in transit; tracking and history visible |
| 5 | Before receipt, inspect available actions and run T03/T04/T10 refusal tests | No local lending; wrong-library/duplicate backend operations refused without new shipment |
| 6 | `waitlist_demo` searches the same title and joins the queue for 合作馆 | FIFO participation recorded for that lender, not the other library |
| 7 | `pickup_demo` opens 待签收 and confirms arrival of #1 | Status available_here; pickup deadline and receipt time visible |
| 8 | `reader` opens 站内通知 and marks arrival notice read | Notice references #1; read state persists on refresh |
| 9 | `pickup_demo` handles 办理借出 with today's date | Status on_loan; due date 14 days later; one local loan |
| 10 | `pickup_demo` handles 办理归还 with a valid date | Status return_pending; same-day return fee is zero |
| 11 | `lender_demo` confirms return at the partner | returned_to_partner; copy returns to owner and is available |
| 12 | `waitlist_demo` opens notices | Exactly one queue-head notice for released partner copy |
| 13 | Participating staff inspect 操作记录 and workbench | Ship, receive, lend, return and confirm-return record actor/library/time |

Switch accounts using logout first. Use the scoped lender/pickup accounts to check library separation. Run the relevant backend refusal tests and inspect record counts alongside the UI action checks.

## Application management checks

Using the now available partner copy, submit a new request as reader. Lender staff review it. Check approval or rejection appears in reader progress and notices. With admin, register a separate test title/copy or import `examples/catalog.csv` to the chosen library. Check title/author search and separate copy IDs.

## Recovery and fee checks

For a separate freshly generated DB, ship #1, stop the service, restart with the same DB, log in again and complete receipt. Record the original request ID/tracking and the final receipt.

The overdue and one-cent-fee automated tests control fixture dates and balances and verify refusal followed by recovery after settlement. Use their output as the fee-boundary evidence.

## Evidence capture

Identify each acceptance run by its date, candidate commit/tag and operators. Use synthetic identities and retain the following captures with the run record.

| Evidence | Capture path |
|---|---|
| Application and approval | `docs/evidence/application.png` |
| Successful shipment | `docs/evidence/shipment.png` |
| Refused operation and record count | `docs/evidence/blocking.png` or terminal capture |
| Arrival and reader notice | `docs/evidence/arrival.png` |
| Partner return and waitlist notice | `docs/evidence/return-waitlist.png` |
| GitHub Actions matrix | Run URL linked to the candidate revision |

The release execution and sign-off are tracked in [submission-checklist](submission-checklist.md).
