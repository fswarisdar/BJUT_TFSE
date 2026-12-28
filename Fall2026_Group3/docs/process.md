# Development process

## Process choice

The development process uses short feature branches and review before merging. Each iteration connects requirements and state rules with implementation, tests and document updates. This fits a three-person course project with shared database and lifecycle rules.

The integrated handoff is the repository baseline. Subsequent changes follow the ownership, review and completion rules below.

## Framework mapping

| Pressman activity | Team work product | Scrum-related artefact or activity |
|---|---|---|
| Communication | Vision, personas and user stories | Product backlog refinement |
| Planning | Must priorities, owner and next action | Sprint backlog and planning |
| Modeling | State diagram, data relations and API contract | Design tasks within the sprint |
| Construction | Code, pytest and Ruff | Increment and Definition of Done |
| Deployment | Demo data, README and reviewed release | Sprint review and feedback |

The three Scrum artefacts are the Product Backlog, Sprint Backlog and Increment. Their commitments can be expressed as Product Goal, Sprint Goal and Definition of Done. A task board should distinguish Backlog, Ready, In Progress, Review and Done.

## Ownership and integration

| Alias | Main area | Shared integration boundary |
|---|---|---|
| A | Users, catalogue, applications, approval and waitlist | `ApplicationService` and common DB |
| B | Shipping, receipt, notification and audit | `CirculationService`, shared with C |
| C | Loans, return, fees, partner return and staff summaries | `LoanPolicy` and `CirculationService` |

Before editing shared methods or schema, agree on the state transition, data fields and test expectations. Keep changes small enough for another member to review.

## Definition of Done

A change is ready to merge when its requirement and owner are clear, relevant success and refusal paths are tested, pytest and Ruff pass, affected documentation is updated and one other member reviews it. Record AI assistance and retain the PR review with the change.

## Iteration planning

Each backlog entry records its requirement, priority, owner, acceptance condition and test evidence. The team reviews completed increments, carries unresolved work forward and updates the matching engineering chapter. Weekly reports link the lecture topic, work period, evidence and one numeric check. Release actions are tracked in [submission-checklist](submission-checklist.md).
