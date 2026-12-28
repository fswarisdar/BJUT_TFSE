# Risk management and responsibility

## Risk register

The register uses qualitative likelihood and impact ratings to prioritize monitoring and response.

| ID | Risk and rating | Mitigation | Monitoring signal | Contingency and owner |
|---|---|---|---|---|
| R01 | Duplicate shipment/copy conflict; high impact | State guards, primary/unique keys and transaction | Concurrency test failure or duplicate row | Stop mutation, inspect current DB and restore verified copy if necessary; B |
| R02 | Shared B/C service changes conflict; medium likelihood | Agree interfaces, short branches and peer review | Overlapping edits or regression | Reconcile changes with tests; B/C |
| R03 | Unauthorized history/notice access; high impact | Ownership and scoped staff authorization | Privacy-test failure | Restrict access and correct guard before demo; A/shared |
| R04 | Windows/Linux behavior differs; medium likelihood | Matrix CI and platform-specific permission checks | OS-specific test failure | Record limitation and fix without dropping business assertions; shared |
| R05 | Demonstration starts without data; medium likelihood | Reproducible source-controlled seed | Seed/startup smoke failure | Generate a fresh named DB and retest; A |
| R06 | Lost DB or accidental overwrite; high impact | Seed refuses overwrite, backup to new file, ignore runtime DBs | Integrity check or unexpected record count | Restore into a new path and validate before switch; C/shared |
| R07 | Delayed integration of delivery materials; medium likelihood | Submission checklist and owner allocation | Overdue report/WR work items | Reallocate document integration work and resolve checklist items; shared |
| R08 | Defect in AI-assisted changes; high impact | Declare assistance, run tests and peer-review evidence | Inconsistent behavior, requirement or test result | Correct the change and rerun affected checks; shared |
| R09 | Demo machine/port unavailable; medium likelihood | Startup instructions, alternate port and prepared evidence | Startup/readiness check fails | Use another local port/machine; final demo owner to be assigned |

## EVA planning scenario

For a checkpoint with planned value PV=10 person-hours, earned value EV=8 person-hours and actual cost AC=9 person-hours:

| Measure | Calculation | Interpretation |
|---|---|---|
| Cost variance | CV=EV-AC=-1 person-hour | Earned work is below spent effort |
| Schedule variance | SV=EV-PV=-2 person-hours | Completed value is below plan |
| Cost performance index | CPI=EV/AC≈0.89 | Review effort allocation |
| Schedule performance index | SPI=EV/PV=0.80 | Prioritize remaining critical work |

The response is to freeze optional features, prioritize core integration and verification, and review the next checkpoint against the work-package baseline. Record the team's checkpoint values with its time log.

## Professional responsibility

The system represents rules governing access to shared physical resources. Incorrect state changes can mislead staff and readers. Enforce authorization and state rules in services, explain refused operations clearly, and use both tests and the invariant argument to evaluate critical behavior.

Use synthetic data, minimize exposure of reader history and agree backup access. The configurable demo fee is represented as an integer-cent balance; staff record settlement after handling the fee outside the application.

## AI and attribution

Retain the integrated handoff as the source baseline and describe subsequent changes in commits. A/B/C maintain their assigned areas and share responsibility for reviewing, testing and explaining the delivered software. AI assistance is recorded in [ai-declaration](ai-declaration.md).

## Freeze and release

Choose the freeze date against the course schedule. Freeze optional features first, complete required tests and documents, then review the candidate before assigning `v1.0`. Track the release gate in [submission-checklist](submission-checklist.md).
