# Formal safety and failure management

## Property and abstraction

Creative increment: no double outbound shipment for one inter-library application.

Let `S(r)` be the number of rows in `ill_shipments` whose `request_id` equals request r. For every reachable committed state produced by the service operations:

```text
Invariant I: for every request r, 0 <= S(r) <= 1.
Ship precondition: status(r) = approved and S(r) = 0,
                   authorized lender and available matching copy.
Ship postcondition: status(r) = in_transit and S(r) = 1,
                    copy unavailable and its current library unset.
```

The abstract state is `(request status, shipment present, copy location, copy available)`. Borrowing and returning are separate later transitions. The partner-return operation updates the same outbound shipment's return marker; it does not create a second outbound row. Historic shipments for other requests are allowed after the copy is released.

## Transition model and traces

| Transition | Pre-state | Post-state or refusal |
|---|---|---|
| Submit | No request | requested, S=0 |
| Approve | requested, S=0 | approved, S=0 |
| Ship | approved, S=0 and matching free copy | in_transit, S=1 |
| Ship again | in_transit, S=1 | Conflict; unchanged |
| Receive | in_transit, S=1, correct pickup staff | available_here, S=1 |
| Lend / local return / partner return | Corresponding permitted state | S remains 1 |
| Cancel / reject | Allowed pre-shipment state | Terminal state, S=0 |

Legal trace: `requested,0 -> approved,0 -> in_transit,1 -> available_here,1 -> on_loan,1 -> return_pending,1 -> returned_to_partner,1`.

Rejected trace: `approved,0 -> ship -> in_transit,1 -> ship -> Conflict -> in_transit,1`.

Concurrent trace: two independent sessions both attempt ship; SQLite admits one writer, which commits the transition to `in_transit`. The second writer then observes the changed state and is refused. A primary key still forbids a second row for that request.

## Preservation argument

Initially there is no shipment, so I holds. Ship is the only normal service transition inserting an outbound row. It requires approval and inserts under the unique primary key `ill_shipments.request_id`. A successful transaction moves the count from zero to one. Failure rolls back both shipment and related changes. Other transitions neither insert a second row for that request nor relax the key. Therefore I is preserved under the defined service transition set.

The argument covers committed states reached through the service transitions. Transaction boundaries, state guards and database keys connect the abstract model to the implementation.

## Code and test correspondence

| Mechanism | Location | Automated evidence |
|---|---|---|
| Approved-only ship guard | `CirculationService._ship` | Complete flow and repeated shipping refusal |
| Unique request key | `circulation_schema.py`, `ill_shipments` | Same-request concurrent shipment test |
| One active shipment per copy | Partial unique copy index | Different requests competing for one copy test |
| Atomic change | `db.transaction`, `perform` | Receipt notification failure rolls back all changes |
| Recovery of committed state | File-backed SQLite | Persisted shipment reopens and is received |

Related safety rules are no local loan while in transit, no receipt by the wrong library and no new loan with a positive unpaid fee. These have dedicated integration or HTTP evidence described in [test-design](test-design.md).

## Failure management

Invalid input and unauthorized operations are rejected before mutation. DB errors roll back the transaction, and the web adapter returns a generic failure rather than raw SQL. In-app notices participate in the transaction: failure to write an arrival notice also rolls back receipt, allowing safe retry.

If a shipment commits but the HTTP response is lost, a repeat returns HTTP 409; refreshing progress exposes the persisted shipment. Recovery uses a backup restored into a new path, followed by integrity checks and operator confirmation before switching service paths. Users log in again after a service restart.
