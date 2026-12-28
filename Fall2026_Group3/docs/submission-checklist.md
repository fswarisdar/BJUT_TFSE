# Course delivery checklist

## Audit result

Audit date: 2026-12-13. The source structure, core capabilities and 13 engineering chapters align with the course's [ProjectSpec](https://github.com/fswarisdar/BJUT_TFSE/blob/main/ProjectTemplate/ProjectSpec.md), [G3 theme](https://github.com/fswarisdar/BJUT_TFSE/blob/main/ProjectTemplate/ProjectIdeas_Groups.md) and [weekly alignment](https://github.com/fswarisdar/BJUT_TFSE/blob/main/ProjectTemplate/LectureProjectAlignment.md).

Verified results: 37 tests passed; Ruff passed; local HTTP catalogue search p95=50.747 ms on 1,000 title/copy records. Source-only initialization, HTTP startup, document links and the required chapter inventory are checked. The remaining release work is listed once in the completion section below.

## Software and creative increment

| Teacher item | Current evidence | Status |
|---|---|---|
| Python 3.11+, pytest, linter, CLI or small web UI | Python package, tests and Ruff configuration | Local Python 3.12 checks passed |
| M1-M2 registration and search | ApplicationService and application/web tests | Implemented; local evidence |
| M3-M4 borrowing, return, separate fee policy | CirculationService, LoanPolicy and fee/loan tests | Implemented; local evidence |
| M5-M6 waitlist, simulated notification, staff reports | Queue, notice, workbench and audit functions | Implemented; local evidence |
| M7-M8 SQLite and automated blocking tests | File DB, in-transit/fee-blocking tests | Implemented; local evidence |
| M9 reader/staff authentication | Salted hashes, sessions and role/scope tests | Implemented; local evidence |
| M10 quantity/date validation | `_date_taken`, ID validation and refusal tests | Implemented; local evidence |
| G3 request-to-partner lifecycle | Request, ship, receive, loan and partner return | Implemented; local evidence |
| Ch21 creative increment: no double ship | `formal.md`, primary key and same-request concurrency test | Model, preservation argument and executable evidence included |

## Engineering chapters

The following table indexes the required chapter content.

| Requirement | File and content | Content check |
|---|---|---|
| Vision and measurable signal | `vision.md` | Scope, lifecycle criteria and measured search target |
| Process and >=3 Scrum/framework mappings | `process.md` | Five mappings, responsibilities and completion gate |
| FR/NFR, 2 personas, >=4 Must stories | `srs.md` | Seventeen functions, six NFRs, two personas and six Must stories |
| CRC/state/features | `requirements-model.md` | Six component responsibilities, lifecycle and ER diagrams, epic-feature-story map |
| Policy seam and >=3 validation rules | `design.md` | Policy isolation, seven validation groups, transaction and API contracts |
| Architecture and >=2 quality scenarios | `architecture.md` | Five scenarios and modular-monolith rationale |
| >=5 threats and controls | `security-privacy.md` | Ten threats, control evidence and role/library matrix |
| FTR issue log >=3 | `qa-reviews.md` | Eight findings with correction and verification, plus FTR procedure |
| Test design and actual results | `test-design.md` | T01-T10 trace, boundary table, JUnit and performance data |
| Formal safety, rejected trace and failures | `formal.md` | Invariant, legal/rejected/concurrent traces and preservation argument |
| Two V(G), COCOMO drivers, 3 DevOps metrics | `metrics-estimate.md` | Measured complexity 6/1, size-based estimate and metric definitions |
| RMMM >=6 and EVA | `rmmm-ethics.md` | Nine risks, response owners and numerical planning scenario |
| Branching/CI policy | `devops.md` and workflow YAML | Review gate, four-job matrix, backup and release procedures |

## Completion actions for final submission

- [ ] Confirm the final roster and account details required by the instructor; A/B/C aliases are used in the current documents.
- [ ] Add WR01-WR12 team reports with dates, evidence and numeric checks in `weekly-reports/`.
- [ ] Add personal homework in `assignments/`, as arranged for the course.
- [ ] Add the LaTeX report, bibliography, figures and compiled PDF in `report/`.
- [ ] Add slides, speaker allocation and demonstration captures in `presentation/`.
- [ ] Execute [manual acceptance](manual-acceptance.md) on the final candidate and attach the captures.
- [ ] Run all four GitHub Actions matrix jobs and retain their URLs; enable the agreed branch-protection rules.
- [ ] Complete peer FTR and retain the review date, roles, issue dispositions and sign-off.
- [ ] Fill the reporting interval and values for the three DevOps metrics and the team's checkpoint PV/EV/AC from its work records.
- [ ] Record the feature-freeze date, review the candidate, set tag `v1.0` and rehearse the 12+3-minute presentation with a live blocking rule.

## Release record

Candidate revision: ________

Freeze date: ________

Review sign-off A/B/C: ________

Final tag and report link: ________
