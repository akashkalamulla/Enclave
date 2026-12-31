# 02 · Database

## What it does

The server now talks to the database, with a role that can't change any table. `docker compose up` brings the tables up to date by itself. The first table is `owner`. There is nothing new on the page yet: `python tests/try_it.py 2` shows it in plain words.

## How it works

- **The logic in plain words**
  - **Two roles, like two keys.** `enclave_migrate` makes and changes tables. `enclave_app` is the server: it reads and writes rows, only where a migration allows it. In the real build the server never gets the strong key.
  - **The start has an order:** PostgreSQL, then the helper `db-roles` (makes the roles), then the helper `migrate` (makes the tables), then the server. If one of them fails, the server does not start.
  - **A migration** is a small file that says how the tables change. The database remembers which ones it has. A finished one never runs again, so a mistake in it needs a new migration.
  - **One request is one envelope.** Everything that it writes is saved together, or nothing is. FastAPI normally answers first and saves then, so the browser could hear "saved" when the saving fails. Here it saves first.
  - **A "no" that leaves a trace:** `raise Refused(401, "wrong_sign_in")`. What the request wrote is saved, then the "no" goes out. It works in a route and in a check before the route. Features 3, 4 and 6 need it (rule 7 in `docs/plans/backend.md`). Every other error undoes everything.
  - **Every wait has an end:** 5 seconds to connect, 5 for a free connection, 30 for one command, 35 when the database says nothing at all, 60 for a forgotten transaction, 5 for a lock in a migration.
- **Data:** the table `owner` with `id`, `created_at`, `email`, `password_hash` and `must_change_password`. The database itself refuses a second owner, and a password that does not start with `$argon2id$`. The server may read, add and change the owner, never delete.
- **API:** no new route. `GET /api/v1/healthz` now also asks the database. The list of all routes is saved in `api/openapi.json`, and a test fails when it is old.
- **Files:** `api/src/enclave/db.py` (the only file that knows how to connect), `config.py` (secret files), `owner.py`, `api/alembic/` (migrations), `docker/db-roles.sh`, and `Refused` in `errors.py`.

**For the next features**

| You want to | Do this |
| --- | --- |
| Use the database in a route | A parameter `session: DbSession` |
| Make a table | A class in its own file, and its name in `api/alembic/env.py`. Then `docker compose exec api alembic revision --autogenerate --rev-id 0002 -m "add sessions"`, and read the new file |
| Give the server rights on it | A `GRANT` in the migration, and a line in `SERVER_MAY` in `api/tests/integration/test_migrations.py`. Without that line a test fails |
| Test with the database | The fixtures `app`, `server` and `tables` in `api/tests/integration/conftest.py`. They know only `enclave_test` |
| Change a route | `docker compose exec api python tests/save_routes.py` |

## Security notes

| What could go wrong | What stops it |
| --- | --- |
| Somebody breaks into the server and deletes tables, or later changes the audit log | The role `enclave_app` can't. Tests try it, and one test holds the full list of its rights for every table |
| The strong key gets to the server by mistake | `check_compose.py` looks at the building copy and at the real build |
| A readable password gets into the database | The database refuses it, whatever the code does |
| Two requests make an owner at the same time | The database allows only one row |
| A password, an email address or a whole row gets into a log | Our log writes only its guest list. An error never repeats the values of a command. PostgreSQL's own log has no commands and no details |
| A secret file is missing, empty or wrong | The start stops and names the file, never its content. An environment variable with the same name does not count |
| A hanging database stops the whole server | The limits above. The health check says "not ok" after 2 seconds |

- In the building copy, the server's window shows the whole text of an error, so that you can find a bug. PostgreSQL can repeat a value in it. There is only test data. The real build never shows it.
- This feature writes no audit events and sends no alerts. They start with feature 4 and 5.

## How to test it by hand

1. `docker compose exec api python tests/try_it.py 2`. Every line says `ok`. Run it twice.
2. `docker compose exec postgres psql -U enclave -c "\d owner"` shows the columns and the two rules. `-c "\dp owner"` shows the rights: `enclave_app=arw` means add, read and write.
3. Try to write a readable password into the table. The database refuses it:
   `docker compose exec postgres psql -U enclave -c "INSERT INTO owner (email, password_hash) VALUES ('a@example.com', 'hunter2')"`
4. Open `http://localhost:5173`, then `docker compose stop postgres`. After some seconds the card says "Not ready". `docker compose start postgres`: it says "Running" again.
5. `docker compose down`, delete the file `secrets/db_app_url`, `docker compose up -d --wait`. It ends with an error, and `docker compose logs db-roles` names the file.
6. `docker compose down`, `docker compose run --rm tools python /docker/dev_secrets.py`, `docker compose up -d --wait`. Everything runs again, now with a new password.

## Tests added

- **server (54 new, 90 together):** good, missing and wrong secret files; what is saved and what is undone; the "no" that stays, from a route and from a check; a database that goes away, hangs or comes back; every limit; up, down and up again; the rights of the server; one owner; the list of routes; the try-it command itself.
- **scripts (7 new, 61 together):** the new secret files; who may get which key.
- Every limit and every right was broken once on purpose, to see that a test notices it.

All commands are in `README.md` under "All checks".

## Skills

| Skill | One thing that it changed |
| --- | --- |
| data-intensive-systems | "Only one owner" is a rule in the database, not a check in the code |
| production-readiness | Every wait has an end, and it saves before it answers |
| software-design-philosophy | The roles are made at every start, not only in an empty database |
| clean-architecture | Only `db.py` knows how to connect. A feature gets a finished session |
| clean-code | In the plan: "no, but save it" has one name, `Refused`. In the review: the try-it command first tries, and then prints |
| superpowers:writing-plans | The list "Review focus". It asked for an email address in an SQL error. That led to PostgreSQL's own log |
| superpowers:executing-plans | A diary of my decisions while building. The next part comes from it |
| superpowers:test-driven-development | Breaking the code on purpose showed two missing tests: a quick restart of the database, and values in the text of an error |
| superpowers:systematic-debugging | A secret file that "can't be read" was not a bug in the script: Docker on Windows holds on to a deleted file |
| superpowers:verification-before-completion | The try-it command ran with a real owner in `enclave`, twice, before the word "works" |

The review of the branch was done by the same Claude that wrote it.

## What is different from the plan

- **PostgreSQL's log has no commands and no details.** The plan wanted this only for passwords. But its normal log also holds the whole refused row.
- **The health check no longer waits for a part that does not let go.** With a hanging database it took 4 seconds instead of 2.
- **One more limit:** 35 seconds, for a database that says nothing at all.
- **The test for the rights does not try `GRANT`.** PostgreSQL gives only a warning there, and does nothing.
- **"Not healthy" (503) is in the list of routes too,** so that the page's client will know it.
- **A clear message** when Docker still holds an old secret file.

The two differences from the spec are D35 in `docs/spec/10-decisions.md`.

## Open questions or follow-ups

- `docs/spec/04-backend.md`, section 8, still names the settings `DATABASE_URL_FILE` and `MIGRATE_DATABASE_URL_FILE`. The server reads the files `db_app_url` and `db_migrate_url`, as in `08-dev-environment.md`. The owner decides if the text changes.
- For wrong input, the list of routes shows FastAPI's own shape of the answer and not ours. It is in `docs/handover.md`, for feature 3.
- The small updates that wait come right after this feature (`docs/handover.md`).
