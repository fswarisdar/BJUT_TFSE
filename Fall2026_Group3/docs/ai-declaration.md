# AI assistance and provenance

## Starting point

The implementation baseline is the integrated G3 group handoff package. Its README records Codex assistance for code and tests. The original handoff note is retained under `handoff/`.

## Repository preparation

Codex assisted with inspecting the whole project, comparing course requirements, organizing the source-only directory, writing engineering documentation and creating CI configuration. It also added demo initialization, policy/boundary/concurrency/recovery/rollback tests and corrected the backup test's OS-specific permission assertion. Core request/transport/loan behavior was retained.

Pytest, Ruff and the search benchmark results are recorded under `docs/evidence/`. A/B/C review the requirements, implementation, test assertions and conclusions within their assigned areas.

## Review responsibilities

| Alias | Review responsibility | Evidence to retain |
|---|---|---|
| A | Requirements, catalogue, identity and application behavior | PR review and application-test results |
| B | Transport, notice/privacy and no-double-ship argument | PR review, transport-test results and invariant trace |
| C | Loan policy, fees, return and reports | PR review, policy-test results and return flow |

Keep review dates, revisions and notes with each change. Team members remain responsible for the delivered behavior and its explanation. Follow the instructor's AI declaration format when assembling the final report.
