# Enclave

Personal zero-knowledge cloud vault (FastAPI + React, Docker). Spec: docs/plan.md. Finished features: docs/features/.

- **Before you plan or build a feature, read docs/handover.md.** It has what the spec does not say: what is decided since, what only the owner can decide, and the known gaps of each feature.
- **The feature in work** has its step-by-step plan in docs/plans/ (the newest file). Its checkboxes show what is done.
- The skills in .claude/skills/ are general advice from well-known books. The spec and the plan win over them.

## Never break these
- The server never sees plaintext, file names or unwrapped keys. All file and name encryption happens in web/src/crypto (Web Worker).
- Nothing key-shaped or decrypted in localStorage, sessionStorage, IndexedDB, caches or logs.
- No single-factor sign-in. Passkey, or password AND TOTP; then device approval; then passphrase in the browser.
- Every security event writes to the audit log in the same transaction. The audit table is INSERT-only.
- Risky actions need step-up (passkey within 5 min).
- Secrets come from files in secrets/, never code, git, env vars or the database.
- Never log secrets, tokens, cookies, passwords, email addresses or file names.
- Losing one account never loses a file, unless the owner turned its backup off. Every piece or copy of a segment on a different account, at most one on MEGA. Only plan_places picks accounts. Moves write+verify before delete.
- Never start a repair by yourself: the owner starts it.

## How we work
- One feature at a time, in the order of docs/plan.md (07-build-plan). Nothing outside the current feature.
- Explain the logic before writing code; propose a plan and wait for approval.
- The owner is learning and writes simple English: explain in short, plain sentences.
- Commit after each task, on the feature branch. Send code to GitHub only when the owner says so.
- Tests first for anything touching sign-in, crypto, placement or the audit log.
- Everything runs in Docker: docker compose exec api ... / docker compose exec web ...
  Never install packages on the host. The one exception is api/.venv: it is for the editor and for the scripts
  of the skills. The app and all tests run in Docker. After api/uv.lock changes: uv sync --project api --frozen
- Done = tests pass, ruff + mypy --strict + eslint + tsc clean, works in the browser,
  API client regenerated, docs/features/NN-name.md written.

## This PC
- Docker project names: `enclave-dev` is the building copy, `enclave-check` is the real build under test.
  `enclave` is reserved for the real Enclave with the owner's files, which gets a folder of its own later.
- The owner has other projects in the same Docker. Work only on the two projects above,
  with `docker compose` in this folder. `docker volume prune`, `docker system prune` and the "clean up" buttons
  of Docker Desktop delete data of all projects: never use them.
- PowerShell: write `curl.exe`, not `curl`. Git Bash: put `MSYS_NO_PATHCONV=1` in front of a docker command
  that has a path like /app or /docker.

## Commands
- Start: docker compose up --build
- API tests: docker compose exec api pytest
- Lint: docker compose exec api ruff check . && docker compose exec api mypy src
- Web tests: docker compose exec web npm test
- Types and lint (web): docker compose exec web npm run typecheck && docker compose exec web npm run lint
- E2E, always against the real build (from task 7 of feature 1 on):
  docker compose -f compose.yaml -f compose.prod.yaml up --build -d --wait
  docker compose -f compose.yaml -f compose.prod.yaml run --rm --build e2e
- API client: docker compose exec web npm run gen:api
- Migrations: docker compose exec api alembic upgrade head
