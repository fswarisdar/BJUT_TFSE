# Test design and traceability

## Strategy and environment

Unit tests cover `LoanPolicy`. Service integration tests use isolated temporary SQLite files for state, policy and concurrency. HTTP tests pass raw requests through the actual handler without binding a public port; WSGI tests verify the HTTPS adapter. A source-only seed test checks reproducible initialization and refusal to overwrite. Manual browser acceptance is a separate activity.

Use `python -m pytest -q` and `python -m ruff check .` with the development environment. The result is 37 passed, with zero failures, errors or skips. Environment and command details are in [verification](evidence/verification.md) and [JUnit](evidence/pytest-results.xml).

## Team acceptance cases

| Team case | Requirement | Main executable evidence | Assertions |
|---|---|---|---|
| T01 | F01 | `test_t01_login_roles_and_logout`, HTTP privacy/role tests | Bad credentials refused; other-reader records inaccessible; staff operations denied to readers |
| T02 | F02-F06 | `test_t02_catalog_search_distinguishes_copies_at_different_libraries`, `test_t02_submit_and_approve_a_request_for_transport` | Copies distinguished; correct route; approved state |
| T03 | F09 | `test_complete_flow_has_one_shipment_and_notifies_fifo`, HTTP transport test | In-transit lending raises conflict and creates no local loan |
| T04 | F08/F09 | Same complete-flow test and HTTP transport test | Wrong handling library/role refused; no receipt recorded |
| T05 | F07-F11 | Complete-flow test | One shipment, receipt, one local loan, local return, partner return and released copy |
| T06 | F09/F10 | `test_reminders_validate_dates_and_unpaid_late_fee_blocks_lending`, `test_t06_one_cent_unpaid_balance_blocks_loan_and_settlement_restores_it`, policy tests | One-day fee 50 cents; 1-cent unpaid balance blocks; settlement permits borrowing |
| T07 | F16 | Validation and invalid-transition tests | Bad quantity/date refused; state/loan preserved |
| T08 | F13-F15 | Application FIFO test, complete-flow and web notification tests | Queue order; correct reader; one notice; summary scope |
| T09 | F17 | `test_t09_shipment_survives_reopening_and_can_be_received` | Original tracking/copy persist; receipt succeeds after recreation; notice survives another reopening |
| T10 | F07 | Complete-flow retry test and `test_t10_same_request_concurrent_shipping_has_one_record` | Sequential/concurrent duplicate attempts leave one shipment and one successful ship audit |

The complete-flow and acceptance tests live in `tests/test_circulation.py`. Application tests live in `tests/test_application.py`, HTTP tests in `tests/test_web.py`. The teacher uses M1-M10; T01-T10 are this team's trace labels.

## Additional regression evidence

| Scenario | Test |
|---|---|
| Two different applications compete for one physical copy | `test_two_concurrent_requests_cannot_ship_one_copy` |
| Repeated receipt does not rewrite first receipt or repeat notice | `test_repeated_receipt_preserves_first_receipt_and_one_notification` |
| Notification write fails after receipt changes begin | `test_failed_receipt_notification_rolls_back_all_changes` |
| Generated source-only demo is valid and never overwrites | `test_demo_is_reproducible_from_source_and_never_overwrites` |
| Backup to new files and restore preserve data | `test_snapshot_can_be_restored_without_overwriting_an_existing_file` |
| Policy can be substituted | `test_policy_can_change_without_changing_circulation_code` |

Every platform executes the backup, no-overwrite and restored-data assertions. POSIX runs additionally check mode 0600; Windows file access is managed through directory ACLs.

## Equivalence and boundary analysis

| Input or state | Classes and boundary examples | Expected result |
|---|---|---|
| Loan quantity | 1 / 0 / negative / boolean | Only exact integer 1 accepted |
| Date format | YYYY-MM-DD / malformed text | Invalid format rejected |
| Return date | Before borrow / on borrow date / on due date / after due date | First rejected; valid dates accepted with policy fee |
| Unpaid fee | 0 / 1 cent / 50 cents | Zero permits, positive unpaid balance blocks |
| Late days | -1 / 0 / 1 / 3 relative to due date | Fee 0 / 0 / 50 / 150 cents |
| Shipment state | requested / approved / already in transit | Only approved can create a shipment |
| Library | designated / participating but wrong role / unrelated | Only designated authorized actor succeeds |
| Existing demo path | Absent / already existing | Create new file / preserve old file and refuse |

The traceability table connects these partitions to the relevant service, policy and HTTP tests. Refused operations are checked through their exception or HTTP result together with persistent business state.

## White-box analysis

`_date_taken` scores V(G)=6 under the decision convention: function entry plus quantity branch, short-circuit quantity predicate, exception handler, canonical-format branch and future-date branch. `LoanPolicy.late_fee_cents` is a straight-line expression with V(G)=1; late-day boundary tests cover its `max` clamp. Reproduce metrics with `python scripts/project_metrics.py`.

## Performance and browser acceptance

The HTTP search benchmark uses 1,000 title/copy records, five warm-up requests and 40 measured requests. Measured p95 is 50.747 ms against the 2,000 ms target. Run `python scripts/benchmark_search.py --output docs/evidence/search-performance.json` to reproduce the procedure.

Follow [manual-acceptance](manual-acceptance.md) for the browser workflow and capture its application, transport, notification and return evidence under `docs/evidence/` or `presentation/`. Keep the final execution date and candidate revision with the captures.
