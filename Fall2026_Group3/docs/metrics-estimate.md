# Metrics and estimation

## Reproducible code measurements

Run `python scripts/project_metrics.py` from the repository root. The application contains 16 Python files, 2,685 physical lines and 2,385 nonblank, non-comment lines. The application count covers `ill_hub/`; tests and supporting scripts are counted separately from this size input.

| Function | V(G) by stated convention | Interpretation |
|---|---|---|
| `circulation._date_taken` | 6 | Quantity guard, boolean short circuit, parsing exception and two date guards |
| `LoanPolicy.late_fee_cents` | 1 | Straight-line expression; business clamp is inside `max` |

The complexity convention is one plus `if/for/while/if-expression`, exception handlers and short-circuit boolean decisions. For a connected binary decision graph the corresponding formula is V(G)=E-N+2. The straight-line fee expression scores one, while its `max` clamp is covered by late-day boundary tests.

Results are retained in [code-metrics.json](evidence/code-metrics.json). The test suite has 37 passed cases, zero failures and zero skips. The HTTP search benchmark reports a median of 44.088 ms and p95 of 50.747 ms over 1,000 title/copy records and 40 measured requests; see [search-performance.json](evidence/search-performance.json).

## COCOMO estimate

The Basic COCOMO organic model uses effort PM = 2.4 × KLOC^1.05 and duration months = 2.5 × PM^0.38. With 2,385 nonblank, non-comment lines as the size input, KLOC=2.385 gives 5.98 person-months and 4.93 months. PM is the model's person-month unit. The estimate describes professional effort for this size and mode; course scheduling uses the team's weekly work packages.

| Driver | Planning assumption | Rationale |
|---|---|---|
| Required reliability | Nominal | Preserve circulation state and reader privacy |
| Data size | Low | Small local catalogue and request dataset |
| Product complexity | Nominal | State/role interactions within one deployment |
| Platform experience | Nominal baseline | Python and SQLite development environment |
| Schedule | Course milestone sequence | Integrate code, documents and verification by release |

These driver assumptions explain the selected mode and planning context. Basic COCOMO applies the size formula above; refinement can incorporate the team's experience and recorded effort.

## DevOps measurement definitions

| Metric | Operational definition | Data source |
|---|---|---|
| Integration frequency | Merged changes per project week | Git and merged pull requests |
| Change lead time | PR creation to reviewed merge | Pull request timestamps |
| Failed-check rate | Failed completed CI runs / all completed CI runs in the reporting interval | GitHub Actions history |

Report each metric over a stated interval, identify retries consistently and link the run or PR records. Update the measurements alongside the weekly report.

## EVA

Use PV, EV and AC from the work-package baseline and time log. The [risk and management chapter](rmmm-ethics.md) provides an EVA planning scenario and its management interpretation.
