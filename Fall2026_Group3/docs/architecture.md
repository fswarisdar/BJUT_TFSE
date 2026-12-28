# System architecture

## Implemented structure

The application is a modular monolith with a browser presentation, Python standard-library HTTP adapter, business services and one SQLite database.

```mermaid
flowchart TD
    UI[Browser HTML CSS JavaScript] --> HTTP[web.py HTTP routes]
    HTTP --> A[ApplicationService]
    HTTP --> BC[CirculationService]
    BC --> P[LoanPolicy]
    A --> I[Shared transitions and catalogue helpers]
    BC --> I
    A --> TX[SQLite transaction boundary]
    BC --> TX
    I --> TX
    TX --> DB[(SQLite database)]
    CLI[CLI and operations tools] --> A
    CLI --> BC
```

The front end is served from `ill_hub/web_assets`. The same services support CLI operations and the optional WSGI adapter. In-app notification records share the business database so receipt and notification can be atomic.

## Quality attribute scenarios

| Attribute | Stimulus and response | Measure and evidence |
|---|---|---|
| Consistency | Two independent service sessions attempt to ship one application | One success, one refusal and one DB shipment; concurrency test |
| Recoverability | A service stops after a committed shipment and is recreated | Same request/copy/tracking can be read and received; reopen test |
| Modifiability | Pickup window, loan days or rate changes | Change/inject `LoanPolicy`; independent policy tests |
| Security | Pickup staff attempts lender-only shipping or reader accesses another notice | Denied with unchanged business data; service and HTTP tests |
| Performance | HTTP catalogue search over 1,000 synthetic title/copy records | p95 50.747 ms over 40 measured requests; target <=2 seconds |

Automated evidence covers consistency, recovery, modifiability and authorization. The performance measurement is recorded in [search-performance.json](evidence/search-performance.json).

## Why this architecture

One database and a three-person team make a single deployment simple to run and explain. Transactions crossing shipment, copy, notice and audit are local. Separating these into microservices would add distributed consistency, separate credentials and operational tasks without a course requirement. Logical module boundaries retain room for later change.

## Deployment limits

The local entry point binds to `127.0.0.1`; it is intended for a single-machine demonstration. The provided WSGI adapter supports an explicitly configured HTTPS origin and Waitress, but actual TLS termination, staff identity management, login throttling and Windows ACLs must be configured and verified for any real deployment.

Sessions are in process memory for up to eight hours. Restarting the service requires login again but does not erase persistent records. Multi-process session sharing and high-write-concurrency operation are outside the current design.

## Evolution

If real library integration is required, define catalogue/notification adapters and a migration plan first. Add the external service only after its required failure semantics and data-sharing rules are agreed. The current course release keeps simulated notifications.
