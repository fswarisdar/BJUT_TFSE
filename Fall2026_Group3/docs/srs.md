# Software requirements specification

## Product boundary and actors

The system runs as a local Python web application with a file-backed SQLite database. One request concerns one physical copy selected at shipment time. A reader, lender library and different pickup library are linked to each request. Roles are reader and librarian; librarians can additionally be scoped to one library. An unscoped librarian is the system administrator.

## Functional requirements and acceptance conditions

| ID | Requirement and acceptance condition | Owner |
|---|---|---|
| F01 | Authenticate valid reader/staff credentials; refuse invalid credentials. Readers see only their requests and notices; privileged operations require staff and the appropriate library. | A/shared |
| F02 | Register a reader with a unique ID and username, usable in later requests and waitlists. | A |
| F03 | Register titles, libraries and individually identified copies, including owner, current location, availability and optional barcode. | A |
| F04 | Search titles/authors and expose each copy's owner, current library and availability. | A |
| F05 | Submit an application tied to reader, title, lender and pickup library; begin in `requested`. Lender and pickup must differ. | A |
| F06 | Lender staff approve or reject a requested application and record progress and a reader notice. Rejected requests cannot ship. | A |
| F07 | Ship an approved request using one matching available copy at the lender; record tracking and set `in_transit`. An application has at most one outbound shipment, including concurrent attempts. | B |
| F08 | Only the designated pickup library receives an in-transit copy. Persist receipt, pickup deadline and location, then set `available_here`. | B |
| F09 | Create one local loan only after receipt at the designated library, within the pickup period, with no unpaid blocking fee. | C |
| F10 | Close a local loan on return and compute overdue fees in `LoanPolicy`. Any positive unpaid fee blocks a new loan; registered settlement restores eligibility. | C |
| F11 | After local return or unclaimed return, lender staff confirm partner return, release the copy at its owner and set `returned_to_partner`. | C |
| F12 | Let a reader view their application's approval, shipment, receipt and local loan/return progress. | Shared |
| F13 | Queue readers by title and lender when no lendable copy exists. On release, notify the active FIFO head. | A/C |
| F14 | Persist in-app review, arrival and waitlist notices for the corresponding reader, with deduplication and read state. | B/shared |
| F15 | Show staff counts and request lists by stage, plus overdue and unclaimed items within authorized scope. | C/shared |
| F16 | Refuse invalid IDs, quantities and dates without partial record changes. Each borrow/return quantity is exactly one; dates use YYYY-MM-DD and cannot be future dates. | Shared |
| F17 | Persist catalogue, requests, transport, loans, queues and notices; reopen the database and continue an in-transit request. | Shared |

Supporting functions include pre-shipment cancellation, incident registration/resolution, overdue/unclaimed reminders, CSV catalogue import and backup to a new file.

## Policy rules

- Default pickup window: 7 days after receipt, inclusive of the deadline.
- Default loan period: 14 days after borrowing; fee starts after the due date.
- Default late rate: 50 cents per day; values are stored as integer cents.
- Borrowing is blocked when any earlier loan has a positive unpaid fee.
- A shipment copy is unavailable until the partner return is confirmed.
- A waitlist notice invites the queue head to submit an application for the available copy.

These policy settings are centralized in `LoanPolicy` and the circulation guards.

## Non-functional requirements

| ID | Requirement | Verification |
|---|---|---|
| NFR01 | Use Python 3.11+ and local SQLite; no external service is required for the demo. | Seed, startup and persistence tests |
| NFR02 | Keep shipment, location, progress, audit and notices atomic on failure. | Transaction rollback test |
| NFR03 | Never expose another reader's private requests or notices through documented APIs. | Authorization tests |
| NFR04 | Keep loan rate/windows in `LoanPolicy`, separate from transport code. | Policy unit tests and design inspection |
| NFR05 | HTTP search p95 at most 2 seconds over 1,000 title/copy records on the demo laptop. | Measured 50.747 ms; [benchmark](evidence/search-performance.json) |
| NFR06 | Refused requests return a reason and preserve business records. | Service/API refusal tests |

## User personas

**P1 Reader.** A student needs a book held by another library and wants to know whether it has arrived. Their primary actions are search, application, progress and private notifications. Clear status labels matter more than transport implementation details.

**P2 Library staff member.** A librarian handles repeated desk tasks and must avoid shipping the wrong copy, signing for the wrong library or lending a book before arrival. They need stage-based queues, clear permitted actions and an audit trail.

## Must user stories

| Story | User story | Acceptance condition | Requirement |
|---|---|---|---|
| US01 Must | As a reader, I want to search and request a partner title for a chosen pickup library. | Matching copies are distinguished; an application ID is returned. | F03-F05 |
| US02 Must | As lender staff, I want to approve or reject a request. | Only requested applications are reviewed by authorized staff; result is visible to the reader. | F01/F06 |
| US03 Must | As lender staff, I want to record a shipment once. | Matching copy moves to transit; sequential/concurrent duplicate attempts create no second shipment. | F07 |
| US04 Must | As pickup staff, I want to receive a delivery and notify its reader. | Correct library receives; one arrival notice is stored; wrong-library attempt changes nothing. | F08/F14 |
| US05 Must | As pickup staff, I want to lend only eligible received books and handle returns. | In-transit/fee-blocked lending is refused; correct lending and return create/close one loan. | F09/F10/F16 |
| US06 Must | As lender staff, I want to confirm partner return and release the copy. | Copy returns to owner, becomes available and the queue head is notified. | F11/F13 |

Should: incident handling, reminders and CSV import. Could: additional display filters. Won't in this release: real SMS, courier tracking API, online payments or campus SSO.

## Course alignment

M1-M2 map to F02-F04; M3-M4 to F09-F10; M5-M6 to F13-F15; M7-M8 to F17 and automated blocking tests; M9 to F01; M10 to F16. G3 specialization maps to F05-F12. The creative increment is the formal safety artefact for F07, supported by code constraints and tests.

The acceptance trace is maintained in [test-design](test-design.md).
