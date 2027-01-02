# Enclave

A private vault for your files, stored on your own cloud accounts. Only your browser can read them.

**Now:** feature 1 of 18 is finished, and the backend of features 2 to 6. Next comes the backend of the other features, then their screens: [`docs/plans/backend.md`](docs/plans/backend.md). The whole spec is in [`docs/spec/`](docs/spec/00-README.md). Enclave is not ready for real files yet.

## First start

You need Docker Desktop, and it must run. Open PowerShell in this folder.

1. Make the secret files. This never changes a file that is there.

   ```powershell
   docker compose run --rm tools python /docker/dev_secrets.py
   ```

2. Start all parts. The first time takes a few minutes, because Docker loads everything. Leave the window open: it shows the logs. `Ctrl C` stops everything.

   ```powershell
   docker compose up
   ```

| Address | What it is |
| --- | --- |
| `http://localhost:5173` | The page |
| `http://localhost:5173/api/v1/healthz` | The server says if it is healthy |
| `http://localhost:8025` | The test mailbox. It catches every email that Enclave sends while you build |
| `localhost:5434` | The test database, user and database `enclave` |
| `localhost:6380` | Redis. Its password is in `secrets/redis_url` |

Only this PC can reach these addresses.

## Every day

| Command | What it does |
| --- | --- |
| `docker compose up --build` | Starts everything. `--build` also takes in changed packages |
| `docker compose up -d --wait` | The same in the background. It ends when all parts are healthy |
| `docker compose ps` | Shows what runs |
| `docker compose logs -f api` | Shows what a part says, here the server. `worker` is the part that sends the emails |
| `docker compose exec postgres psql -U enclave` | Opens the database |
| `docker compose exec api python tests/try_it.py 6` | Tries feature 6, and says every step in plain words. Without a number it shows what there is |
| `docker compose down` | Stops everything. The data stays |
| `docker compose down -v` | Stops everything and deletes the **test data** of the building copy, nothing else |

When you save a file, the server, the worker and the page take it in by themselves. The worker needs up to 10 seconds for it.

## The way of a change

| Branch | What is in it |
| --- | --- |
| `backend/02-database` and so on | One feature, while it is being built |
| `fix/updates-2027-01-15` and so on | A repair, or the small updates |
| `dev` | Finished features with green checks. You test here |
| `production` | Only what you tested in `dev` and said yes to |

To test `dev` on this PC, when nobody works on another branch:

```powershell
git switch dev
docker compose up --build -d --wait
```

## Updates of other people's programs

- **Small ones:** GitHub's robot (Dependabot) suggests them every week. They come in together before each new feature: on a branch, then `dev`, your test, `production`.
- **Big ones** never come in by themselves. A job looks for them every Monday and writes them into the [log](https://github.com/akashkalamulla/Enclave/issues?q=label%3Abig-update). It also reminds you before the repairs for our version end. Close an issue only when its update is in `production`.
- **Look now:** on GitHub, "Actions", "big updates" on the left, "Run workflow". Red means that a list did not answer. Then try again later.

The whole rule is D33 in [`10-decisions.md`](docs/spec/10-decisions.md).

## All checks

GitHub runs this list on every push (`.github/workflows/checks.yml`). It works on this PC too, from top to bottom. While you build, you need only the lines in the middle, and the server and the page must run for them.

When a test fails on GitHub, the page of that run says under "Annotations" which one, and why. Everybody can read this, so there are no secrets in it.

```powershell
docker compose run --rm tools python /docker/dev_secrets.py
docker compose up --build -d --wait
docker compose run --rm tools python -m unittest discover -s /docker
docker compose --profile "*" config --format json | docker compose run --rm -T tools python /docker/check_compose.py
docker compose -f compose.yaml -f compose.prod.yaml --profile "*" config --format json | docker compose run --rm -T tools python /docker/check_compose.py
docker compose exec -T api ruff check .
docker compose exec -T api ruff format --check .
docker compose exec -T api mypy
docker compose exec -T api bandit -q -r src
docker compose exec -T api pip-audit --skip-editable
docker compose exec -T api pytest -q
docker compose exec -T web npm run lint
docker compose exec -T web npm run typecheck
docker compose exec -T web npm test
docker compose exec -T web npm audit --omit=dev
docker compose down
docker compose -f compose.yaml -f compose.prod.yaml up --build -d --wait
docker compose -f compose.yaml -f compose.prod.yaml run --rm --build e2e
docker compose -f compose.yaml -f compose.prod.yaml down -v
```

## The real build

The same code, small and strict: behind the web server Caddy, without tools and without admin rights. A robot browser tests it. It has its own name (`enclave-check`) and its own test data, so it can run next to the building copy.

```powershell
docker compose -f compose.yaml -f compose.prod.yaml up --build -d --wait
docker compose -f compose.yaml -f compose.prod.yaml run --rm --build e2e
```

Look at it yourself at `http://localhost:8090`. The robot's pictures are in `web/e2e-results/`. When you are done, this removes it with its test data, and nothing else:

```powershell
docker compose -f compose.yaml -f compose.prod.yaml down -v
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
| `423` and `locked` when you sign in | Five tries from your address were wrong. Wait as long as it says, or take another device. In the building copy, this ends every lock at once: `docker compose exec postgres psql -U enclave -c "DELETE FROM ip_lockout"` |
| `port is already allocated` or `ports are not available` | Copy `.env.example` to `.env`, change that number, start again |
| `secret file ... does not exist` | `docker compose down`, then step 1 of "First start", then start again |
| `container enclave-dev-api-1 is unhealthy`, or the same with `worker` | `docker compose logs api` or `docker compose logs worker` says why, in the last line. If a secret file is missing: `docker compose down`, then step 1 of "First start", then start again |
| `service "db-roles" didn't complete successfully` | `docker compose logs db-roles` says why. If a secret file is missing: `docker compose down`, then step 1 of "First start", then start again |
| `password authentication failed for user "enclave"` in that log | The file `secrets/postgres_password` is newer than the database. Put the old one back. Or `docker compose down -v`: this deletes the test data, and the next start makes a new database |
| `service "migrate" didn't complete successfully` | `docker compose logs migrate` says why. `Can't locate revision` means: the database is newer than the code, because you were on a newer branch. Go back to that branch, or delete the test data with `docker compose down -v` |
| `superuser password is not specified`, but the file is in `secrets/` | An old container still holds the time when the file was missing. `docker compose down`, then start again |
