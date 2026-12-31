# Feature 2 · Database: the plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax.

**Status:** approved by the owner on 2026-12-31, with three additions: a "no" that is saved (task 3), the test owner only in `enclave_test` (task 6), and the corrected spec (task 7).
**Branch:** `backend/02-database`, from `dev`

**Goal:** The server talks to the database with a role that can't change any table. Migrations build the tables. The first one is `owner`.

**Architecture:** Two small helper containers run at every start and then end: `db-roles` makes the two database roles, `migrate` builds the tables. Only then does the server start. The server knows only the password of its own weak role.

**Tech Stack:** PostgreSQL 18, SQLAlchemy 2.1.10 (async), asyncpg 0.32.0, Alembic 1.20.1

**Spec:** `docs/spec/07-build-plan.md` (feature 2), `04-backend.md` sections 2, 8, 9 and 10, `08-dev-environment.md` sections 2 and 3, `docs/plans/backend.md` (rules 3 and 5)

## 1. What the owner gets

| You do | You see |
| --- | --- |
| `docker compose up` | The tables are there. No extra command |
| `docker compose exec api python tests/try_it.py 2` | Each step in plain words: the server's role tries to change a table and is refused |
| Take one secret file away and start | The server does not start, and says which file is missing |
| Stop the database | The card on the page says that the server has a problem. It recovers without a restart |

**Two roles, like two keys**

| Role | May | Who has its password |
| --- | --- | --- |
| `enclave_migrate` | Make and change tables | Only the helper `migrate`. While building also `api`, because the tests need it |
| `enclave_app` | Read and write rows, only where a migration allows it | The server |

If somebody breaks into the server later, they can't delete a table or change the audit log. Feature 4 depends on this.

## 2. The table `owner`

| Column | Type | Rule |
| --- | --- | --- |
| `id` | uuid | Primary key, made by the database |
| `created_at` | timestamptz | Now |
| `email` | text | Needed |
| `password_hash` | text | Needed. The database accepts only a text that starts with `$argon2id$`, so a readable password can never get in |
| `must_change_password` | boolean | No |

- **Exactly one row,** and the database itself makes sure of it (a unique index over a fixed value). A check in the code could be passed by two requests at the same time.
- The spec lists more columns. They come with the feature that uses them: the code from the app with feature 3, the vault keys with feature 9. For the vault keys the handover has open points (no format number, no key version), so today we would only guess.

## 3. Routes and screens

- **Routes:** no new one. `GET /api/v1/healthz` (public) now also asks the database. It still says only "ok" or "not ok".
- **Screens:** feature 2 has none in `06-ui-screens.md`. The card of feature 1 shows the new state by itself.
- **The list of all routes** starts here: `api/openapi.json`, and a test that fails when it is old.

## 4. Skills

| Skill | One thing that it changed |
| --- | --- |
| data-intensive-systems | "Only one owner" is a rule in the database, not a check in the code |
| production-readiness | Every wait has an end: connecting, waiting for a free connection, each SQL command, each lock. And a try with FastAPI showed that it says "saved" before it saves. Now it saves first |
| clean-code | "No, but save it" has one name, `Refused`. The checks of feature 6 are dependencies, and a dependency can't return an answer. So the same line works in a route and in a check |
| software-design-philosophy | The roles are made at every start, not only in an empty database. So your existing test database needs no reset, a new password works at the next start, and a restored backup gets its roles back |
| clean-architecture | Only `db.py` knows how to connect. A feature gets a finished session and never sees the address or the password |
| superpowers:writing-plans | The list "Review focus" |

## 5. What is different from the spec

1. A helper makes the roles at every start. The spec has a script that runs only once, in an empty database. If that one breaks in the middle, it never runs again.
2. The table starts with the five columns above.
3. `npm run gen:api` and MSW wait for round 2, because they belong to the screens (D31).

## Global constraints

- Secrets only from files in `secrets/`. An environment variable with the same name must not count.
- A missing, empty or wrong secret file stops the start. The text names the file, never its content.
- Never in a log: values of SQL commands, email addresses, passwords.
- `enclave_app` gets rights table by table, written in the migration. Nothing by default.
- The real build never gives `api` the password of `enclave_migrate`, and it has no test database.
- Tests use only the database `enclave_test`. A test helper refuses every other name.
- `/healthz` never says which part is broken.
- PostgreSQL's own log holds no SQL command and no details of an error. Without that rule it writes the whole refused row into its log, with the email address.

## Review focus

1. The database goes away while the server runs: `/healthz` says 503, other requests fail within seconds, and all of it recovers without a restart (task 3).
2. The commit fails: the answer is an error, never "saved" (task 3).
3. A second start, or a new password in the secret files: the helpers bring it in order, and no data is lost (task 1).
4. An SQL error holds an email address: it is not in our log (task 3), and not in PostgreSQL's log (task 1).
5. A secret file is a folder, empty, or ends with a line break (task 2).

---

### Task 1: The secret files and the two roles

**Files:** `docker/dev_secrets.py`, `docker/db-roles.sh` (new), `docker/check_compose.py`, their tests, the three Compose files, `secrets/README.md`

- [x] **Step 1: Tests first.** `dev_secrets`: makes `db_app_url` and `db_migrate_url` as `postgresql+asyncpg://ROLE:PASSWORD@postgres:5432/enclave`, two different passwords, shows only names. `check_compose`: in `enclave-check`, a service other than `migrate` and `db-roles` that gets `db_migrate_url` is a problem, and so is `ENCLAVE_TEST_DB`. In both projects, a service other than `db-roles` and `postgres` that gets `postgres_password` is a problem.
- [x] **Step 2:** `db-roles`: the postgres image, starts when `postgres` is healthy, runs one script, ends. It can run again and again. Both roles: no superuser, no new roles, no new databases. Nobody else may connect. `enclave_test` only when `ENCLAVE_TEST_DB=yes`, which only `compose.override.yaml` sets. PostgreSQL writes no SQL commands and no error details into its log, so no password and no row gets in there.
- [x] **Step 3:** Look by hand: start twice, change one password file, start again, sign in with the new one. A missing file: the helper ends with its name.
- [x] **Step 4:** One more line in "All checks" and in `checks.yml`: `check_compose.py` also looks at the real build.
- [x] **Step 5:** Commit.

### Task 2: The server reads its secret file

**Files:** `api/src/enclave/config.py`, `api/tests/unit/test_config.py`, `api/tests/helpers.py`

**Produces:** `read_secrets(*names: str, folder: Path = Path("/run/secrets")) -> dict[str, SecretStr]` (raises `SettingsError` with the names of all missing files), and `Settings.db_app_url: SecretStr`

- [ ] **Step 1: Tests first.** A good file, with and without a line break at the end. Missing, a folder, empty: `SettingsError` with `secrets/db_app_url` in its text. Two missing files: both names. An address that is not one: the name of the file, and nothing of its content, also not in the traceback. An environment variable `DB_APP_URL` changes nothing.
- [ ] **Step 2:** Write the code, see them pass, commit.

### Task 3: Connect, and save before the answer

**Files:** `api/pyproject.toml`, `api/uv.lock`, `api/src/enclave/db.py` (new), `api/src/enclave/errors.py`, `api/src/enclave/main.py`, `api/tests/integration/` (new), `docs/plans/backend.md`

**Produces:** `Base`, `make_engine(url: SecretStr) -> AsyncEngine`, `db_session(request) -> AsyncIterator[AsyncSession]`, `DbSession = Annotated[AsyncSession, Depends(db_session, scope="function")]`, `database_answers(engine) -> Check`, `Refused(status: int, code: str)` in `errors.py`, and `create_app(settings=None, checks=None)`, where `None` means the check of the database

**Two ways to end a request that did not go well**

| In the code | What was written | The answer | For |
| --- | --- | --- | --- |
| Any error, also `HTTPException` | Undone | 500, or the number of the `HTTPException` | A real failure |
| `raise Refused(401, "wrong_sign_in")` | **Saved** | 401 `{"code": "wrong_sign_in"}` | A "no" that must leave a trace: `login_attempt`, the audit event, the alert |

Why not return the 401 answer? The checks of feature 6 (`gate_checks`) are dependencies, and those can only raise, not return. Tried on 2026-12-31: `Refused` works in both, and it is saved before the answer goes out.

- [ ] **Step 1:** Add the three packages inside a container. `uv sync --project api --frozen` for the editor.
- [ ] **Step 2: Tests first,** against `enclave_test`: a route that saves, and the row is there. A route that breaks after saving, and the row is not there. A commit that fails gives 500. **`Refused` in a route: the answer is 401, and the row is there. The same from a dependency. An `HTTPException`: the row is not there. `Refused`, but the commit fails: 500, not 401.** The database is gone: `/healthz` says 503 in under 3 seconds, and 200 again when it is back. An SQL command that takes too long is stopped. An SQL error with an email address: nothing of it in the log.
- [ ] **Step 3: `db_session` and `Refused`.** The owner said "you do it". Explain the saving piece to the owner in a few plain sentences.
- [ ] **Step 4:** Limits: 5 seconds to connect, 5 seconds for a free connection, 10 connections, 30 seconds for one SQL command, 60 seconds for a transaction that does nothing.
- [ ] **Step 5:** Write the rule about the two ways into the rules of [`backend.md`](backend.md), because every feature reads them, and name features 3, 4 and 6 there.
- [ ] **Step 6:** See all tests pass, commit.

### Task 4: The first migration

**Files:** `api/alembic.ini`, `api/alembic/env.py`, `api/alembic/versions/0001_owner.py`, `api/src/enclave/owner.py`, `api/Dockerfile`, the Compose files, tests

- [ ] **Step 1: Tests first,** against `enclave_test`, with the role of the server: up, down and up again works. The tables in the code and in the database are the same. A second owner is refused. A password that is not hashed is refused. `CREATE TABLE`, `ALTER TABLE`, `DROP TABLE` and `TRUNCATE` are refused. A list says for every table exactly which rights the server has, so a new table without a decision makes the test fail.
- [ ] **Step 2:** Alembic with the secret `db_migrate_url`, and 5 seconds limit for waiting for a lock.
- [ ] **Step 3:** The helper `migrate` in both builds: after `db-roles`, before `api`.
- [ ] **Step 4: The rights are the owner's piece. The owner writes it, so stop here.** Leave `TODO(human)` in the migration. Hint: the server must read the owner, make the owner once, and change the password later. It never deletes the owner. Which of `SELECT`, `INSERT`, `UPDATE`, `DELETE` does it need? While the piece is empty, the migration must fail and make no table. A table without its rights would stay that way, because a finished migration never runs again.
- [ ] **Step 5:** See all tests pass, start the real build, commit.

### Task 5: The list of all routes

**Files:** `api/openapi.json`, `api/tests/save_routes.py`, `api/tests/unit/test_openapi.py`

- [ ] **Step 1: Test first:** the file is the same as `create_app().openapi()`. When not, the text of the error names the command: `docker compose exec api python tests/save_routes.py`.
- [ ] **Step 2:** Write the command and the file, see the test pass, commit.

### Task 6: One command to try it

**Files:** `api/tests/try_it.py`

- [ ] **Step 1:** `python tests/try_it.py 2` says in plain words what it does and what came out:
  1. The server says it is healthy.
  2. Which migration the database has.
  3. The server's role tries `CREATE`, `ALTER` and `DROP`, and is refused each time.
  4. It makes a test owner, a second one is refused, and everything is undone. **Only in `enclave_test`, never in `enclave`.** So it still works when a real owner exists (feature 3).
  5. A server without its secret file does not start, and names the file.
  6. What to look at in `psql`.
- [ ] **Step 2:** It works twice in a row and leaves nothing behind, also when `enclave` and `enclave_test` already have an owner. An unknown number lists what there is. It ends with 1 when a step came out wrong. Commit.

### Task 7: Review, checks, dev, the owner's test

- [ ] **Step 1:** `clean-code` as a review of the whole branch.
- [ ] **Step 2:** Every command under "All checks" ends with 0. Also once with an empty database.
- [ ] **Step 3: Correct the spec** where it is different now (the owner's yes from 2026-12-31): feature 2 in `docs/spec/07-build-plan.md`, the folder `postgres-init` and the two "Write by hand" in `docs/spec/08-dev-environment.md`, and the decision as D35 at the end of `docs/spec/10-decisions.md`.
- [ ] **Step 4:** The note `docs/features/02-database.md` with the part "Skills", `README.md` with help for the new errors, the box in `docs/plans/backend.md`, commit.

The next steps have no box, because git and GitHub show them: push, green, merge into `dev`, green, the owner's test, the owner's yes, `production`.
