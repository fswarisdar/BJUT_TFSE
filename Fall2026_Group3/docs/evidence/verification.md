# Local verification record

Date: 2026-12-13, Asia/Shanghai.

Environment: Windows AMD64, CPython 3.12.10, pytest 9.2.0, Ruff 0.17.7. A project virtual environment supplies the verification tools.

## Automated results

```text
python -m ruff check --no-cache .
All checks passed!

python -m pytest -q -p no:cacheprovider --junitxml=docs/evidence/pytest-results.xml
37 passed in 81.66s
```

The 37 cases cover applications, permissions, catalogue data, queues, transport, local loans, fee boundaries, reminders, backup and HTTP/WSGI behavior. Transport regressions include concurrent shipment of one request, reopening an in-transit shipment, repeated receipt and transaction rollback after a notification write failure.

Machine-readable result: [pytest-results.xml](pytest-results.xml). Total: 37; failures: 0; errors: 0; skipped: 0.

## Code measurement

`python scripts/project_metrics.py` reported 16 application Python files, 2,685 physical lines, 2,385 nonblank/non-comment lines, `_date_taken` V(G)=6 and `late_fee_cents` V(G)=1 under its documented decision convention. See [code-metrics.json](code-metrics.json).

## HTTP search performance

Command: `python scripts/benchmark_search.py --titles 1000 --samples 40 --output docs/evidence/search-performance.json`.

| Parameter or result | Value |
|---|---|
| Dataset | 1,000 titles and 1,000 available copies |
| Warm-up | 5 requests |
| Measured sample | 40 HTTP search requests |
| Results per request | 1,000 catalogue hits |
| Median | 44.088 ms |
| p95 | 50.747 ms |
| Maximum | 74.272 ms |
| Acceptance target | p95 <=2,000 ms |
| Outcome | Passed |

Measurement includes the local HTTP request, database search, JSON response transfer and client JSON decoding. Percentile uses the nearest-rank method. Raw parameters/results: [search-performance.json](search-performance.json).

## Fresh source-only startup smoke

Executed separately with the ordinary Python 3.12 interpreter and a new temporary database, without installing application dependencies:

```text
python -m ill_hub.demo --db <new temporary path>           exit 0
python -m ill_hub.operations --db <same path> check        exit 0
python -m ill_hub.web --db <same path> --port 0            started
GET /                                                    200
GET /styles.css                                          200
GET /app.js                                              200
GET /api/session                                         200
POST /api/login as lender_demo                           200
GET /api/requests/1/circulation                           ship action available
```

The smoke check generates its own temporary database and verifies HTTP startup, static assets, login and permitted action discovery. The harness stops its server and releases its temporary files after execution.

## Packaging checks

Python files passed syntax parsing; local Markdown links resolved; saved metrics matched fresh script output. The source archive includes code, documents and evidence and excludes runtime DBs, `.venv`, logs and caches.
