# Requirements models

## Lifecycle model

The request lifecycle uses the following persisted state machine.

```mermaid
stateDiagram-v2
    [*] --> requested: reader applies
    requested --> approved: lender approves
    requested --> rejected: lender rejects
    requested --> cancelled: lender cancels
    approved --> cancelled: lender cancels before shipment
    approved --> in_transit: lender ships one copy
    in_transit --> available_here: pickup library receives
    available_here --> on_loan: eligible reader collects
    available_here --> return_pending: unclaimed after deadline
    on_loan --> return_pending: local return
    return_pending --> returned_to_partner: owner confirms physical return
    rejected --> [*]
    cancelled --> [*]
    returned_to_partner --> [*]
```

An open incident prevents normal progression until resolved and is stored in the incident table. Overdue status is derived from the loan due date.

## CRC responsibilities

| Class or component | Responsibility | Collaborators |
|---|---|---|
| `ApplicationService` | Credentials, roles, catalogue, applications, approval, queue | DB transaction, catalogue helpers, common state operations |
| `CirculationService` | Shipping, receipt, loans, return, notices and staff summaries | ApplicationService, LoanPolicy, integration functions |
| `LoanPolicy` | Pickup/loan deadlines and overdue fee computation | CirculationService |
| `integration` | Allowed transitions, copy movement and queue head operations | Both services and caller-owned transaction |
| `db.transaction` | Persistent connection and atomic commit/rollback | Services |
| `WebApplication` | HTTP validation and API/service adaptation | ApplicationService and CirculationService |

`enqueue_notice` stores in-app notifications in the same database transaction as the triggering operation.

## Data relationships

```mermaid
erDiagram
    USERS ||--o{ LOAN_REQUESTS : submits
    BOOK_TITLES ||--o{ BOOK_COPIES : has
    BOOK_TITLES ||--o{ LOAN_REQUESTS : requested
    LIBRARIES ||--o{ BOOK_COPIES : owns
    LOAN_REQUESTS ||--o| ILL_SHIPMENTS : ships_once
    BOOK_COPIES ||--o{ ILL_SHIPMENTS : moves_over_time
    ILL_SHIPMENTS ||--o| LOCAL_LOANS : enables
    LOAN_REQUESTS ||--o{ REQUEST_EVENTS : records
    LOAN_REQUESTS ||--o{ CIRCULATION_AUDIT : audited
    LOAN_REQUESTS ||--o{ CIRCULATION_INCIDENTS : may_have
    USERS ||--o{ READER_NOTIFICATIONS : receives
    USERS ||--o{ WAITLIST_ENTRIES : queues
```

`ill_shipments.request_id` is the primary key. A partial unique index on `copy_id WHERE returned_at IS NULL` prevents simultaneous active use of one copy. Historic shipments of that copy may exist for different requests after return. `local_loans.request_id` is also its primary key. Optional notification links allow waitlist notices without an application ID.

## Feature decomposition

| Epic | Feature | Stories | Implementing area |
|---|---|---|---|
| Discovery/application | Catalogue, request and review | US01/US02 | A |
| Physical transfer | Unique shipment and designated receipt | US03/US04 | B |
| Circulation | Eligible lending, fee and local return | US05 | C |
| Reuse and visibility | Partner return, FIFO, history and notices | US06 and shared visibility | A/B/C |

## Important rejected transitions

Shipping from `requested`, lending from `in_transit`, receipt by the lender account and partner return before `return_pending` are rejected. Services enforce authorization and state within the operation boundary; the UI exposes the resulting permitted actions.
