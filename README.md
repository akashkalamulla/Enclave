# Enclave

A private vault for your files, stored on your own cloud accounts. Only your browser can read them.

**Now:** feature 1 of 18 is being built. The plan is in [`docs/plans/`](docs/plans/), the whole spec in [`docs/spec/`](docs/spec/00-README.md).

## First start

You need Docker Desktop, and it must run. Open PowerShell in this folder.

1. Make the secret files. This never changes a file that is there.

   ```powershell
   docker compose run --rm tools python /docker/dev_secrets.py
   ```

2. Start the database, the queue and the test mailbox.

   ```powershell
   docker compose up -d --wait postgres redis mailpit
   ```

The server and the page follow with feature 1. After that, `docker compose up` starts everything.

| Address | What it is |
| --- | --- |
| `http://localhost:8025` | The test mailbox. It catches every email that Enclave sends while you build |
| `localhost:5434` | The test database, user and database `enclave` |
| `localhost:6380` | Redis |

Only this PC can reach these addresses.

## Every day

| Command | What it does |
| --- | --- |
| `docker compose ps` | Shows what runs |
| `docker compose logs -f postgres` | Shows what a part says |
| `docker compose exec postgres psql -U enclave` | Opens the database |
| `docker compose down` | Stops everything. The data stays |
| `docker compose down -v` | Stops everything and deletes the **test data** of the building copy, nothing else |

## Checks

```powershell
docker compose run --rm tools python -m unittest discover -s /docker
docker compose --profile "*" config --format json | docker compose run --rm -T tools python /docker/check_compose.py
```

## Python on this PC

The app and its tests run in Docker. The venv in `api/.venv` is only for your editor (names, types, hints) and for the small scripts of the skills. Make it, or bring it up to date after a change of the packages:

```powershell
uv sync --project api --frozen
```

## If something is wrong

| You see | Do this |
| --- | --- |
| `failed to connect to the docker API` | Start Docker Desktop and wait until it is ready |
| `port is already allocated` or `ports are not available` | Copy `.env.example` to `.env`, change that number, start again |
| `secret file ... does not exist` | `docker compose down`, then step 1 of "First start", then start again |
