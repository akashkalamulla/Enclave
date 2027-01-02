# Enclave

Personal zero-knowledge cloud vault (FastAPI + React, Docker). Spec: docs/plan.md. Finished features: docs/features/.

- **Before you plan or build a feature, read docs/handover.md.** It has what the spec does not say: what is decided since, what only the owner can decide, and the known gaps of each feature.
- **Where we are:** docs/plans/backend.md has the order, the branch names and the rules of this round. The feature in work
  has its own step-by-step plan in docs/plans/ (the newest file with a date). Checked boxes are done.
- **Skills are part of every feature (D34).** Load the skill with the Skill tool before the step that it belongs to, and
  follow it. docs/spec/ and the owner's decisions win over a skill. Plan: software-design-philosophy, clean-architecture,
  and what the table in D34 adds for this plan. Code: clean-code. Before the push: clean-code again, over the whole branch.
  Gates: software-quality-playbook. The superpowers skills in D34 too, if the account has them.
  Every plan and every note in docs/features/ has a part "Skills": each skill used, and one thing that it changed.

## Never break these
- The server never sees plaintext, file names or unwrapped keys. All file and name encryption happens in web/src/crypto (Web Worker).
  In the backend round the test browser in api/tests/ plays this part, only with test data (D31).
- Nothing key-shaped or decrypted in localStorage, sessionStorage, IndexedDB, caches or logs.
- No single-factor sign-in. Passkey, or password AND TOTP; then device approval; then passphrase in the browser.
- Every security event writes to the audit log in the same transaction. The audit table is INSERT-only.
  One exception (D39): tries from addresses without a place in the log are counted in the same transaction, and get one joint entry.
- Risky actions need step-up (passkey within 5 min).
- Secrets come from files in secrets/, never code, git, env vars or the database.
- Never log secrets, tokens, cookies, passwords, email addresses or file names.
- Losing one account never loses a file, unless the owner turned its backup off. Every piece or copy of a segment on a different account, at most one on MEGA. Only plan_places picks accounts. Moves write+verify before delete.
- Never start a repair by yourself: the owner starts it.

## How we work
- First the backend of all features, then the screens (D31). One feature at a time, in the order of docs/plans/backend.md.
  Nothing outside the current feature.
- Every change goes: own branch -> dev -> the owner tests it there -> production (D32). Only green checks go on.
  You may push your branch and dev. Push production only after the owner tested dev and said yes.
- Updates of other people's programs (D33): all open small ones together on fix/updates-YYYY-MM-DD, before each new feature
  and when a reminder arrives in the log. Big ones never without the owner's yes, also when they are green. The log is the
  issues on GitHub with the label big-update. They stay open until production: never write "closes #6" in a commit.
- This repository is public, with all its old versions. Keep these out of code, documents, commits and logs: secrets,
  email addresses, names of the owner's other projects, details of the owner's PC. Such notes go into docs/private/
  (git ignores it).
- Explain the logic before writing code; propose a plan and wait for approval.
- The owner is learning and writes simple English: explain in short, plain sentences.
- Commit after each task, on the feature branch.
- Tests first for anything touching sign-in, crypto, placement or the audit log.
- Everything runs in Docker: docker compose exec api ... / docker compose exec web ...
  Never install packages on the host. The one exception is api/.venv: it is for the editor and for the scripts
  of the skills. The app and all tests run in Docker. After api/uv.lock changes: uv sync --project api --frozen
- Done = every command under "All checks" in README.md ends with 0, api/openapi.json is up to date, the owner can try it
  (docs/plans/backend.md, rule 5), docs/features/NN-name.md written. A screen also: works in the browser,
  API client regenerated.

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
- Are the checks on GitHub green? PowerShell, with your branch at the end. Ask at most once a minute: without a sign-in
  GitHub answers 60 times an hour. Green means: head_sha is your commit, and conclusion is success.
  (irm "https://api.github.com/repos/akashkalamulla/Enclave/actions/workflows/checks.yml/runs?per_page=1&branch=dev").workflow_runs | select head_sha, status, conclusion, html_url
