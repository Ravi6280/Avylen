# AVYLEN development instructions

## Start each session

1. Read this file, [project status](PROJECT_STATUS.md), [architecture](ARCHITECTURE.md) and [roadmap](ROADMAP.md). Check for more specific instructions in the files' directories.
2. Confirm the project root contains manage.py. Inspect the current implementation, callers, models, tests and relevant local changes before editing. Treat the status snapshot as dated evidence. Verify assumptions against the running environment and source.
3. Identify the requested outcome and its limits. A roadmap item does not authorize execution. Respect read-only and stop-after-reporting requests.

## Routine work

- Work autonomously in small, testable phases. Execute the necessary commands, diagnose errors, fix in-scope causes and verify the result. Ask for a decision only when a material choice, missing access or explicit approval requires it.
- Preserve the Django app boundaries, existing database relationships, identifier constraints, transactions and working behavior. Prefer focused edits over rewrites. Protect unrelated user changes.
- Use PowerShell from the project root and the existing virtual environment. If the base Python path is inaccessible, compare sandbox and normal-user access before proposing environment repairs. Do not print environment files, credentials, API keys, authorization headers or database URLs.
- Prefer dry runs when supported. Inspect command code before assuming a preview is safe. Staging creates a record. Keep staging, candidate approval, importing and publishing separate.
- Never delete existing data, run bulk imports, change live catalogue records or candidate states, or retrain or replace ML models without explicit approval for that scope. Never automatically approve artwork. Preserve manual publication and licensing review. Keep new imports unpublished.

## Validation and handoff

- Run focused tests and relevant regressions. Mock external APIs in automated tests. Use an isolated database for all write-dependent tests. Verify the effective backend, database name and test target before running them. Never use avylen_db for test writes. Use disposable PostgreSQL when testing PostgreSQL-specific behavior.
- Run Django checks and migration consistency checks when relevant. Typical PowerShell commands are below. Run them only within the authorized environment.

~~~powershell
& .\.venv\Scripts\python.exe -B manage.py check
& .\.venv\Scripts\python.exe -B manage.py makemigrations --check --dry-run
~~~

- After each completed development phase, update [PROJECT_STATUS.md](PROJECT_STATUS.md) with the date, changes, validation scope, failures, remaining risks and next step. If the user restricts edits, respect that boundary and report the pending documentation update.
- Report what changed, what was actually tested, and which actions remain unverified or require approval. Stop at the requested phase boundary.
