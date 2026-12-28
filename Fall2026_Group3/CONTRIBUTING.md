# Team contribution guide

Use A, B and C as temporary member identifiers. A maintains applications/catalog/authentication, B transport/notifications, C circulation/policy/reports. Shared files such as `circulation.py` require coordination because B and C currently share the same service class.

## Changes and review

Create a short-lived branch from the current main branch, for example `feature/a-catalog`, `feature/b-transport` or `feature/c-loans`. Keep code, tests and relevant docs in the same pull request. Ask at least one other member to review. Configure the corresponding branch protection and required checks in GitHub.

Before proposing a merge, run:

```sh
python -m ruff check .
python -m pytest -q
```

Use your virtual environment's interpreter. Never remove a business assertion merely to make CI green. Changes to the state machine, authorization, policy or database schema need tests for both allowed and refused actions.

## Commit provenance

The initial baseline is the integrated group handoff package. Describe subsequent changes in commit messages, record AI assistance and associate test evidence with the tested revision.

## Repository hygiene

Do not commit virtual environments, local databases, runtime logs, real reader information, `.env` files or credentials for real services. Public synthetic demo passwords in `ill_hub/demo.py` are intentional teaching fixtures. Use the seed command instead of sharing changing binary databases.

## Course artefacts

Maintain team WR reports separately from individual homework. Link each weekly entry to its work period, commits and numeric check. The `v1.0` tag identifies the reviewed final delivery. Follow [the submission checklist](docs/submission-checklist.md) for release materials.
