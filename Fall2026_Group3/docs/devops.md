# Development operations

## Repository structure and branch policy

The code package is `ill_hub/`, with tests under `tests/` and course chapters under `docs/`. Runtime files are ignored and can be regenerated. The workflow uses `main` and short feature branches, a pull request, one peer review and passing checks before merge.

Merge repository updates with the current team revision and inspect `git status` before committing. Configure required checks and branch protection according to this policy. Retain the commit and PR links with weekly evidence.

## Continuous integration

`.github/workflows/checks.yml` triggers on push, pull request and manual dispatch. The matrix contains Ubuntu/Windows and Python 3.11/3.12. Each job installs pinned development dependencies, runs Ruff and pytest, generates a new synthetic DB and checks integrity. `PYTHONUTF8=1` keeps Python text output consistent across Windows and Linux, including Chinese demo messages. Workflow permissions are read-only and checkout does not persist Git credentials.

The configuration uses [checkout](https://github.com/actions/checkout) and [setup-python](https://github.com/actions/setup-python). Include `.github` in the uploaded repository and retain each matrix job's result link with the candidate revision. Local execution results are recorded in [verification](evidence/verification.md).

## Local demonstration

Use the README commands to create a virtual environment, generate a new DB and start `python -m ill_hub.web --db demo.local.sqlite3 --port 8000`. If 8000 is occupied, use 8001 in both the command and browser URL. Keep the terminal running. Stop using Ctrl+C. Generating an already existing DB is refused; use a fresh filename for another demonstration.

Application startup requires no third-party Python packages. pytest/Ruff are development tools; Waitress in `requirements-prod.txt` is optional for the WSGI path.

## Optional pilot deployment

The existing WSGI entry point requires `ILL_DB_PATH` and an HTTPS `ILL_PUBLIC_ORIGIN`. A trusted TLS reverse proxy and one Waitress process are a possible deployment. Real identity provisioning, login rate limits, access permissions and a verified backup process are deployment tasks; they are not required to run the local course demo.

Sessions are held in process memory. Use one service process with this session design; restarting requires users to log in again. Use the configured HTTPS/WSGI deployment path for a hosted service.

## Backup and restore

```sh
python -m ill_hub.operations --db demo.local.sqlite3 check
python -m ill_hub.operations --db demo.local.sqlite3 backup snapshot-01.sqlite3
python -m ill_hub.operations --db snapshot-01.sqlite3 backup restored-01.sqlite3
python -m ill_hub.operations --db restored-01.sqlite3 check
```

Choose a new destination filename for each backup and inspect the restored copy before switching service paths. Backups use SQLite's consistent backup API and integrity/foreign-key checks. POSIX backup mode is 0600; configure Windows directory ACLs for the service and backup accounts.

`python -m ill_hub.operations --db demo.local.sqlite3 remind` generates notices idempotently by deduplication key. A hosted installation can invoke this command from its daily scheduler.

## Release gate

Before `v1.0`: merge reviewed changes, run checks on the candidate revision, attach weekly evidence, complete the final report and presentation, confirm member identities and execute the manual demo. Record the freeze date and release sign-off in [submission-checklist](submission-checklist.md).
