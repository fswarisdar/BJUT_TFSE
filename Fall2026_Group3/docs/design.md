# Design and reliable programming

## Module boundaries

`ApplicationService` owns users, catalogue, request submission/review and waitlists. `CirculationService` coordinates physical movement and local circulation. B and C share this service and its transaction boundary. Shared transition and copy helpers live in `integration.py` so both service areas use consistent state rules.

`LoanPolicy` hides the 7-day pickup window, 14-day loan window and 50-cent daily rate. It computes dates and integer-cent fees without SQL or HTTP. A policy test changes all three values without changing circulation code. Authentication and permission checks remain outside this policy.

## Operation transaction

1. Resolve the server-side session and require librarian role.
2. Open `db.transaction`, which uses SQLite `BEGIN IMMEDIATE` for writes and enables foreign keys.
3. Read the current application and check action-specific library authorization.
4. Validate state, copy, date and relevant policy.
5. Write transport/loan changes, location, progress, notice and audit within the same transaction.
6. Commit on normal exit or roll back on an exception.

The single transaction avoids a received application with no corresponding location/notice update. SQLite serializes competing writers; unique constraints provide an additional invariant. Read-only transactions use a consistent snapshot and `query_only`.

## Input validation

| Input | Rule | Refusal effect |
|---|---|---|
| ID | Exact integer, positive and within SQLite integer range; referenced record must exist | Reject without state mutation |
| Quantity | Exact integer equal to 1; booleans, zero and negatives are invalid | No loan/return change |
| Date | Canonical YYYY-MM-DD, not future; borrow not before receipt, return not before borrow | No loan/fee mutation |
| Copy/barcode | Correct title and owner; copy located at owner and available; supplied ID/barcode agree | No shipment |
| Library | Action must be performed by authorized participant and designated handling library | No progress change |
| Text | Type, trimmed content, length and NUL checks | Validation message |
| CSV | Known headers, title/author/barcode present, maximum 500 copies and valid metadata | Whole import rolls back |

The web layer checks Host, JSON type, request size, origin where applicable and `X-ILL-Request: 1`. Services then validate business values, permissions and state transitions.

## Database constraints

- One shipment per request: primary key on `ill_shipments.request_id`.
- One active shipment per copy: partial unique index `ill_active_shipment_copy`.
- One local loan per request: primary key on `local_loans.request_id`.
- One copy barcode per owner: partial unique index for non-empty barcodes.
- One unread/unnotified queue participation per reader/title/lender: active queue unique index.
- One notification per deduplication key: unique `reader_notifications.dedup_key`.

Unknown or disallowed transitions are rejected by `advance_request`. Schema initialization adds compatible columns to older demonstration databases.

## HTTP contract

| Method and path | Purpose | Access |
|---|---|---|
| GET `/api/session` | Current user or null | Public |
| POST `/api/login`, `/api/logout` | Session lifecycle | Credentials/session |
| GET `/api/catalog`, `/api/reference` | Catalogue and reference data | Logged-in user |
| GET/POST `/api/requests` | List permitted requests / reader applies | Scoped staff/reader |
| POST `/api/requests/{id}/review` | Approve or reject | Lender staff/admin |
| GET `/api/requests/{id}` | Progress | Owning reader or participating staff |
| GET `/api/requests/{id}/circulation` | Shipment, loan, permitted actions | Same progress authorization |
| POST `/api/requests/{id}/operations` | Perform ship/receive/lend/return etc. | Action-specific staff |
| GET `/api/notifications` | Own notices | Reader |
| POST `/api/notifications/{id}/read` | Mark own notice read | Owning reader |
| GET `/api/workbench`, `/api/audit` | Summaries and audit | Scoped staff |
| POST `/api/catalog/import` | Atomic CSV import | Authorized staff |

POST bodies are JSON and include `X-ILL-Request: 1`. Business conflicts map to HTTP 409, validation to 400, authentication to 401 and permission errors to 403; private missing/inaccessible records may return 404. A repeated shipment request returns 409, and the client can refresh progress to inspect the recorded shipment.

## AI and review

AI assistance is described in [ai-declaration](ai-declaration.md). Code and document changes follow the review procedure in [qa-reviews](qa-reviews.md).
