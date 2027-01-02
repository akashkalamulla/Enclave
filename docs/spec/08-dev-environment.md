# 08 · Development environment and deployment

Docker runs **from the first feature**, so development uses the same services as production. `docker compose up` starts everything. Nobody installs Python, Node, Postgres or Redis on the host. One exception (D30): a Python venv in `api/.venv`, only for the editor and for the small scripts of the skills.

## 1. Repository layout (monorepo)

One repository holds both halves, so the API and the screens that use it always fit together.

```text
enclave/
├── CLAUDE.md                 # root rules for AI agents (see 09-agent-instructions.md)
├── .claude/skills/           # general skills about good code, architecture, data and production
├── README.md                 # how to run it
├── compose.yaml              # services shared by development and production
├── compose.override.yaml     # development only; loaded automatically by `docker compose up`
├── compose.prod.yaml         # production only: Caddy, read-only containers, no dev ports
├── Caddyfile                 # production web server config (HTTPS, headers, SPA, /api proxy)
├── .env.example              # copy to .env; non-secret settings only
├── secrets/                  # git-ignored secret files, mounted with Compose `secrets:`
├── docker/
│   ├── db-roles.sh           # makes the roles enclave_app, enclave_migrate and the enclave_test DB, at every start (D35)
│   ├── redis.sh              # starts Redis with its password, which stands on no command line
│   ├── dev_secrets.py        # makes the secret files that are missing
│   └── check_compose.py      # checks the Compose files: open ports, who gets which secret
├── docs/
│   ├── plan.md               # links into the spec
│   ├── frontend-plan.md      # links into the spec, for the pages
│   ├── handover.md           # what is decided, open or not solved, and is not in the spec
│   ├── spec/                 # this spec, with a picture of every approved board in design/
│   ├── plans/                # backend.md: the order and where we are. And one step-by-step plan per feature
│   ├── private/              # notes that must not be public; git ignores this folder
│   ├── prompts/              # the text to start a coding session with
│   └── features/             # one note per finished feature (07-build-plan.md template)
├── api/                      # FastAPI backend (layout in 04-backend.md §9)
└── web/                      # React frontend (layout in 05-frontend.md §10)
```

## 2. Compose services

| Service | In development | In production |
| --- | --- | --- |
| `api` | FastAPI with auto-reload; `./api/src` mounted in; port 8000 internal | `prod` image target, non-root, read-only filesystem |
| `worker` | Same image as `api`, runs the Taskiq worker and the clock for timed jobs (from feature 5). When it dies, Docker starts it again (`restart: on-failure`) | `prod` image target, like `api`. `on-failure` is not enough here: after a restart of the PC or of Docker, it stays off. Each part needs a rule for that (feature 18) |
| `web` | Vite dev server on `http://localhost:5173`; `./web` mounted, `node_modules` in a named volume | No service: Caddy serves the static build |
| `postgres` | Port 5434 bound to `127.0.0.1` only (for `psql` and GUI tools). Other programs on the owner's PC use 5432 and 5433 | Internal network only, data on an encrypted disk |
| `redis` | Port 6380 bound to `127.0.0.1` only. Another project on the owner's PC uses 6379. It has a password (`docker/redis.sh`) | Internal only, with a password; append-only file on so queued jobs survive restarts |
| `mailpit` | Catches all outgoing email; inbox at `http://localhost:8025` | Not used: real SMTP |
| `caddy` | Not used | The only public service: ports 80 and 443, automatic HTTPS |

**Dev details:**

- **One origin in the browser.** Vite forwards `/api` and the WebSocket to `http://api:8000`, so the browser sees a single origin, as it will behind Caddy. Cookies behave the same, and **passkeys work on `localhost` without HTTPS** (`WEBAUTHN_RP_ID=localhost`).
- **`PUBLIC_ORIGIN` follows the ports in `.env`,** because the live line takes only the exact address of the page (D38). `check_compose.py` watches that.
- **Who is asking (D39).** Caddy and Vite tell the server the address of the visitor in `X-Forwarded-For`. Caddy believes it only from the PC itself and from Docker, where Tailscale Serve comes in. Who reaches the server directly could make up any address, so `api` never gets an open port. `check_compose.py` watches that.
- If saved changes don't show up on Windows or macOS bind mounts, turn on file-watch polling in `vite.config.ts`.
- **Three Compose files.**
  - `compose.yaml` holds what both environments share.
  - `compose.override.yaml` adds the dev pieces and is loaded automatically.
  - Production runs `docker compose -f compose.yaml -f compose.prod.yaml up -d`.
- **One Dockerfile per app, two targets.**
  - `api/Dockerfile`: `dev` (with test and lint tools) and `prod` (small, non-root, no compilers).
  - `web/Dockerfile`: `dev` (Vite server) and `build` (outputs static files copied into the Caddy image).
- **Secrets work the same way in both environments.** Files in `secrets/` are mounted read-only with Compose `secrets:`, so code reads them exactly as in production.
- **Tests need nothing extra.** They run inside the containers. API tests use the `enclave_test` database in the same Postgres. testcontainers isn't needed.

## 3. Secret files (`secrets/`, git-ignored)

| File | What | How to create (dev) |
| --- | --- | --- |
| `postgres_password` | Admin password of the database | `docker compose run --rm tools python /docker/dev_secrets.py` |
| `db_app_url` | asyncpg URL for `enclave_app` | The same command |
| `db_migrate_url` | asyncpg URL for `enclave_migrate` | The same command |
| `redis_url` | Redis URL with the password of Redis | The same command |
| `server_master_key` | 32 random bytes (base64) wrapping per-credential data keys | The same command |
| `audit_signing_key` | Ed25519 private key (PEM) | `openssl genpkey -algorithm ed25519` |
| `vapid_private_key` | Web Push private key (public key goes in `.env`) | `npx web-push generate-vapid-keys` or py_vapid |
| `smtp_url` | SMTP URL (dev: `smtp://mailpit:1025`). Only the worker gets it | The same command |
| `maxmind_license_key` | GeoLite2 download key. **Not needed yet:** only with the country check (D39) | Free MaxMind account |

The Google OAuth client ID and secret are **not** files. They're entered in the UI (AddAccount, step A) and stored envelope-encrypted.

## 4. Daily commands

```bash
docker compose up --build                       # start everything and watch the logs
docker compose exec api alembic upgrade head    # apply migrations
docker compose exec api alembic revision --autogenerate -m "add folders"
docker compose exec api pytest                  # API tests
docker compose exec api ruff check . && docker compose exec api mypy
docker compose exec web npm run gen:api         # regenerate the TS client after any API change
docker compose exec web npm test                # unit + component tests (add -- --watch while working)
docker compose exec web npm run lint            # ESLint (import rules, no-HTML rules)
docker compose exec web npm run typecheck       # tsc --noEmit
docker compose exec web npx playwright test     # end-to-end tests against the running stack
docker compose logs -f worker                   # follow background jobs
docker compose exec postgres psql -U enclave    # look inside the database
docker compose down                             # stop; data stays in volumes
docker compose down -v                          # stop and wipe all data for a fresh start
```

## 5. Testing the phone (from the screens of feature 8 on)

Web Push and installing the PWA need **HTTPS at a real address** that the phone can reach. For those steps, expose the dev stack through a tunnel such as **Tailscale Serve** or **Cloudflare Tunnel**, and set `PUBLIC_ORIGIN` and `WEBAUTHN_RP_ID` to the tunnel hostname. iPhones only get Web Push for web apps added to the Home Screen.

## 6. CI (proposed)

Run on every push:

1. `docker compose build`
2. `api`: `ruff check`, `mypy --strict`, `bandit`, `pip-audit`, `pytest` (unit + integration)
3. `web`: `npm ci`, `npm run lint`, `npm run typecheck`, `npm test`, `npm audit --omit=dev`
4. Check that `api/openapi.json` is up to date, and with the screens the generated API client too (`npm run gen:api` + `git diff --exit-code`)
5. Playwright e2e against the Compose stack (Chromium, with a virtual authenticator), including the **zero-knowledge test**
6. Before a release: a Playwright run against the **production build behind Caddy** with the strict CSP

Only a change with green checks goes on: from its own branch to `dev`, and after the owner's test to `production` (D32). When a test fails, the check writes its name and its reason into notes that everybody can read, without secrets (`docker/failed_tests.py`).

## 7. Production deployment

One Docker Compose stack on a small VPS or home server, built from the same files plus `compose.prod.yaml`. Only Caddy is reachable from the internet.

| Service | Reachable from | Role |
| --- | --- | --- |
| `caddy` | Internet, ports 80/443 | Automatic HTTPS, security headers, serves the built SPA, forwards `/api/*` to `api` |
| `api` | Caddy only | Uvicorn running FastAPI |
| `worker` | Nothing | Taskiq worker for background jobs |
| `postgres` | `api`, `worker` | Metadata and audit log; encrypted disk |
| `redis` | `api`, `worker` | Queue, live messages, short-lived state of an approval. The lockouts stand in PostgreSQL (D39). AOF on |

**Caddy responsibilities:**

- HSTS.
- CSP: `default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self'; img-src 'self' blob:; media-src 'self' blob:; connect-src 'self'; worker-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'; require-trusted-types-for 'script'`.
- `Cross-Origin-Opener-Policy: same-origin`, `Cross-Origin-Resource-Policy: same-origin`, `Referrer-Policy: no-referrer`, and `Permissions-Policy` (camera, microphone, geolocation and payment off; passkeys for self only).
- Caching: hashed assets `immutable` for 1 year; `index.html` and the service worker `no-cache`.
- SPA fallback: `try_files {path} /index.html`.
- `/api/*` reverse-proxied to `api:8000` (with WebSocket).
- It passes on who is asking (`X-Forwarded-For`), from what stands directly in front of it and from nobody else (D39). When something else than Tailscale Serve stands there, or nothing, the trusted ranges must change, here and in `api/src/enclave/ip.py`.

**Operations:**

- **Secrets:** Docker secret files mounted read-only (or a cloud KMS); nothing secret in env vars or images.
- **Images:** official base images pinned by digest; rebuilt when updates land.
- **Upgrades:** pull the new images, run `alembic upgrade head` in a one-off container (migrate role), then restart `api` and `worker`.
- **Backups:** nightly `pg_dump`, encrypted with `age`, copied off the server, with a **monthly restore test**. Files are already spread across Google and MEGA. The database backup is what lets you find and rebuild them, so without it the pieces are unusable.
- **Monitoring:** Prometheus metrics and OpenTelemetry traces stay on the internal network. Alert when a job fails twice in a row (once, until it has worked again; D38) or an account stops responding.
- **Container hardening:** non-root users, read-only root filesystems, `cap_drop: [ALL]`, `security_opt: [no-new-privileges:true]`, and tmpfs only where needed (spool on its own capped volume).
- **Clock:** NTP kept in sync (TOTP and WebAuthn depend on it).
