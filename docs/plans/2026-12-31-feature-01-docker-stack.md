# Feature 1 · Docker stack and first page: the code plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** approved by the owner on 2026-12-31, with four changes: the folder `C:\Enclave`, a Python venv, ten general skills, and another Claude account writes the code.
**Done and tested:** every checked box below. **Next:** the first push, at the end of this file.
**Date:** 2026-12-31

**Goal:** One command starts all parts of Enclave on your PC, and a page with your approved menu shows that the server runs.

**Architecture:** A FastAPI server and a React page run in their own containers, next to PostgreSQL, Redis and a test mailbox. The browser knows only the address of the page, and the page's server passes `/api` on to the API. The same code is also built as the real, strict version behind Caddy, and a robot browser tests that version on every change.

**Tech Stack:** Python 3.14, FastAPI, React 19, Vite 8, TypeScript, Tailwind 4, PostgreSQL 18, Redis 8, Docker Compose, Caddy, Playwright, GitHub Actions

**Spec:** in `docs/spec/`: `07-build-plan.md` (feature 1), `08-dev-environment.md`, `04-backend.md` section 9, `05-frontend.md` sections 7, 9 and 10, `06-ui-screens.md` (Shared app shell), `09-agent-instructions.md`. From the updates design (in `docs/private/`, not in git) only the rows "from feature 1" in its section 8.

Sections 1 to 6 are for you, the owner. Sections 7 to 11 are for the one who builds it.

---

## 1. What you get

![The page after feature 1](2026-12-31-feature-01-page.png)

| You do | You see |
| --- | --- |
| Type `docker compose up` | All parts start together |
| Open `http://localhost:5173` | The page in the picture. The card says "Running" |
| Stop the server | The card says "No answer" after 13 seconds at most. When the server is back, it says "Running" again. You don't reload the page |
| Change a word in the code and save | The page or the server updates itself after a moment |
| Open `http://localhost:8025` | The test mailbox. It is empty now. Later it catches every email that Enclave sends while you build |
| Send the code to GitHub | All checks run there. You get a green tick or a red cross |

It has no sign-in, no files and no cloud accounts yet. It is the ground that the other 17 features stand on.

---

## 2. The idea in plain words

```mermaid
flowchart LR
  B["Your browser"]
  subgraph D["Docker on your PC: enclave-dev"]
    direction LR
    W["web<br/>the page"]
    A["api<br/>the server"]
    P[("postgres<br/>the database")]
    R[("redis<br/>short notes")]
    M["mailpit<br/>test mailbox"]
  end
  B -->|"localhost:5173"| W
  W -->|"/api"| A
  A -.->|"later"| P
  A -.->|"later"| R
  B -->|"localhost:8025"| M
```

- **Image and container.** An image is a packed program, like a frozen meal. A container is one running copy of it. You can throw a container away at any time, and the image makes a new one.
- **Volume.** This is the part that stays. The database writes into a volume. `docker compose down` throws away the containers and keeps the volume. `docker compose down -v` deletes the volume too.
- **Network.** The parts find each other by name. The page's server simply calls `http://api:8000`. From your PC you reach only the parts that open a port, and nobody else in your Wi-Fi reaches them.
- **One address.** Your browser knows only `localhost:5173`. Everything that starts with `/api` is passed on to the server. This is the Vite proxy. Cookies and passkeys will need it later.
- **Auto-reload.** Your code folder is visible inside the container. When you save a file, the program sees it and starts again. Windows doesn't tell Docker about a saved file, so the programs look for changes by themselves, several times a second.
- **Two builds of the same code.** The building copy is fast and has all tools inside. The real build is small and strict: no tools, no admin rights, and the page may load only its own files. We test the real build from the first day, because strict rules are hard to add later.

---

## 3. What only you can do

| When | What |
| --- | --- |
| While you build | Docker Desktop must run |
| Tasks 2 and 6 | Your two small pieces (section 4) |
| Before task 8 | Turn on a passkey or two-step sign-in for your GitHub account. The repository stays public for now (D32). When the code is sent there for the first time, a window asks you to sign in |
| At the end | Go through the list in task 8 together |

---

## 4. Two small pieces for you

I write the test and a hint. You write a few lines, and the test tells you if they are right. If you don't want to, I write them.

1. **Is the server healthy?** (`api/src/enclave/health.py`, task 2, about 2 lines.) You get a list with one answer for each part, for example `[True, True, False]`. Give back "ok" or "not ok". Think about this: what is right when the list is empty?
2. **What does the card say?** (`web/src/shell/badge.ts`, task 6, about 8 lines.) For each of the four states, give back the word and the colour from the picture.

---

## 5. My calls, please check

**You will notice these**

1. **The code is in `C:\Enclave`,** as you wanted. Your spec is in `docs/spec/`, and from now on it is changed only there. The folder in Downloads is the old copy. The real Enclave with your files gets another folder later (decision D30).
2. **The card "Server" is new.** It is not in your approved pictures, so please look at it in section 1. It goes away when the real page "All files" is built (feature 10).
3. **The menu shows the invented numbers of the picture,** like 3 links and 26.6 GB. Its entries don't open anything yet. Each entry and each number becomes real with its own feature.
4. **The test database uses port 5434, and Redis 6380.** Other programs and projects on your PC use 5432, 5433 and 6379.
5. **In a small window the menu sits above the page.** The bar at the bottom of the phone comes in feature 8, as your build plan says.

**From the updates design.** Your yes to this plan also covers these parts of that design, and no others:

- the building copy has its own name in Docker (`enclave-dev`), so it stays apart from the real Enclave later;
- every answer and every log line carries the version;
- the health check shows only "ok" or "not ok" and the version;
- every unexpected error gets a code like `E-7Q4K`, and never shows a name;
- the code lives in a repository on GitHub (public for now, D32), and every change is checked there, also as the real, strict build.

**Inside**

6. The log has a guest list: only fields on the list are written. So a file name can't slip into the log by mistake.
7. No package that is younger than 3 days gets in. Bad versions are often found in that time.
8. TypeScript 6, not the newest 7. The code checker (typescript-eslint) [can't work with 7 yet](https://typescript-eslint.io/users/dependency-versions/).
9. `httpx2` instead of `httpx`. It is the same library, [continued by the Pydantic team](https://github.com/pydantic/httpx2), because the old one gets little work now.
10. The database's admin password gets its own file, `secrets/postgres_password`. The list in the spec did not have it.
11. The server checks for missing secret files from feature 2 on, because it reads its first secret there. Until then Docker only warns with the name of the missing file, and a new database does not start. `docker/dev_secrets.py` repairs it.
12. The first tests for parts of the page come now and not in feature 2, because the card needs them.

---

## 6. Not in this feature

- Sign-in, accounts, files, and every table in the database. The database runs, but the server uses it from feature 2 on.
- The small message "Something went wrong" with the error code. It is not drawn yet.
- The real Enclave on your PC, numbered versions, the `enclave` command and backups. They come in feature 18.

---

## 7. Global Constraints

Every task includes these rules.

- "Secrets live in files (Docker secrets under `secrets/`), never in code, git, environment variables or the database."
- "Never log secrets, tokens, cookies, passwords, email addresses or file names."
- Nothing in `localStorage`, `sessionStorage`, IndexedDB or a cache. No third-party scripts, fonts or CDNs. No `dangerouslySetInnerHTML`, `eval` or `new Function`.
- Never install packages on the host. The app and all tests run in Docker. `api/.venv` is only for the editor and the scripts of the skills.
- Python: fully typed, `mypy --strict` clean, `ruff` format and lint. TypeScript: `strict`. Exact versions, lock files committed, `npm ci` in Docker.
- "For words and layout, the picture wins." No one-off colours: every colour comes from `tokens.css`. Controls are at least 44 px high, icons 18 px with stroke 1.8, focus is `outline: 2px solid #5eead4; outline-offset: 2px`.
- Every published port is bound to `127.0.0.1`. Every image is pinned with its digest (`docker buildx imagetools inspect <image>` shows it).
- Docker project names: `enclave-dev` for building and `enclave-check` for the real build under test. The name `enclave` belongs to the real Enclave and is never used here.
- Other projects of the owner run on the same Docker. Never stop, change or delete anything of them. Never run `docker volume prune` or `docker system prune`.
- Run the commands in PowerShell, with `curl.exe` instead of `curl`. In Git Bash, commands with paths like `/app` need `MSYS_NO_PATHCONV=1`.

---

## 8. Versions

Looked up on 2026-12-31. Each is the newest one that is at least 3 days old and works with the others. Python and PostgreSQL stay one version behind the newest (3.15 and 19), because other packages need time to follow. Newer ones come later through Dependabot. The packages are locked in `api/uv.lock` and `web/package-lock.json`, and the first five images and `uv` are pinned.

| Where | Versions |
| --- | --- |
| Images | `python:3.14.11-slim-trixie`, `node:26.15.1-trixie-slim`, `postgres:18.7-trixie`, `redis:8.8.6-trixie`, `caddy:2.11.9-alpine`, `axllent/mailpit:v1.35.1`, `ghcr.io/astral-sh/uv:0.14.0`, `mcr.microsoft.com/playwright:v1.66.1-noble` |
| Server | fastapi 0.169.1 (never `fastapi[standard]`, it brings a telemetry sender), uvicorn[standard] 0.58.0, pydantic 2.14.4, pydantic-settings 2.16.4, structlog 26.1.0 |
| Server, tools | pytest 9.2.0, pytest-asyncio 1.5.0, httpx2 2.18.2, ruff 0.17.8, mypy 2.5.0, bandit 1.9.4, pip-audit 2.10.1 |
| Page | react and react-dom 19.3.1, lucide-react 1.96.0, @fontsource-variable/inter, /space-grotesk and /jetbrains-mono 6.0.1 |
| Page, tools | vite 8.4.6, @vitejs/plugin-react 6.4.0, typescript 6.0.3, tailwindcss and @tailwindcss/vite 4.3.5, vitest 5.1.2, jsdom 31.3.0, @testing-library/react 16.3.3, /dom 10.4.2 and /jest-dom 8.0.0, eslint 10.17.0, @eslint/js 10.0.1, typescript-eslint 8.77.0, eslint-plugin-react-hooks 7.1.1, globals 17.15.1, @playwright/test 1.66.1, @axe-core/playwright 4.14.1, @types/react 19.3.4, @types/react-dom 19.3.0, @types/node 26.6.12 |
| GitHub | `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1` (v7.0.1), `actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9` (v7.0.2) |

---

## 9. Files

| File | What it is responsible for |
| --- | --- |
| `compose.yaml` | What both builds share: `api`, `postgres`, `redis`, the secret, the volumes. Project name `enclave-dev` |
| `compose.override.yaml` | Building only: `web`, `mailpit`, `tools`, ports, mounted code. Docker loads it by itself |
| `compose.prod.yaml` | The real build: `caddy`, `e2e`, read-only containers. Project name `enclave-check` |
| `Caddyfile` | The strict web server of the real build |
| `docker/dev_secrets.py`, `docker/check_compose.py`, with a test file each | Makes missing secret files. Checks names, ports, images and secrets of the Compose files |
| `api/src/enclave/config.py` | Settings, checked at the start |
| `api/src/enclave/health.py` | The health check |
| `api/src/enclave/errors.py` | One shape for all errors, and the error codes |
| `api/src/enclave/logs.py` | The log and its guest list |
| `api/src/enclave/middleware.py` | Version, `no-store`, one log line for each request, catches bugs |
| `api/src/enclave/main.py` | `create_app`: puts it all together |
| `web/src/styles/tokens.css` | Every colour, corner and font |
| `web/src/ui/` | Small parts without knowledge of Enclave: `Logo`, `IconButton`, `Meter`, `StatusBadge` |
| `web/src/shell/` | The frame of the app: `Shell`, `SideMenu`, `TopBar`, `ServerCard`, `use-health.ts`, `badge.ts` |
| `web/src/shell/sample-data.ts` | The only place with invented values |
| `web/e2e/shell.spec.ts` | The robot browser's test against the real build |
| `.github/workflows/checks.yml`, `.github/dependabot.yml` | Checks on every push, updates of other people's code |

`web/src/shell/` is not in the folder tree of the spec. It stands above the features: it may use them, and they never use it.

---

## 10. Review Focus

What can go wrong for you, and where it is tested:

1. **A port is already taken** (5432 is, on this PC). You change one number in `.env` and start again. Task 4, step 5.
2. **A fresh copy without secret files.** Docker warns with the name of the file, the database does not start, and `README.md` says how to repair it. Task 4, step 5.
3. **A package was added, but the old package folder is still in its volume.** `docker compose up --build` installs it, instead of "module not found". Task 5, step 1 (tried).
4. **The server hangs or starts again.** The card never stays on "Checking", and it recovers without a reload. Task 6, step 1.
5. **Windows line endings.** A script that was saved with them does not start in Linux. Every text file has Linux line endings, also on Windows. Task 1.

---

## 11. The tasks

The test code here is shortened for reading: imports are left out, and `ruff format` gives it its final form.

### Task 1: The repository (done)

`C:\Enclave` is a clone of the owner's repository. The branch `dev` (first called `main`) has the spec, the rules and the skills. Everything else is on the branch `feature/01-docker-stack`.

- [x] Ignore rules, Linux line endings for every text file (`git ls-files --eol` shows no `w/crlf`), and `.dockerignore` as a list of what is allowed
- [x] The spec in `docs/spec/`, without the old pictures and without the one-file copy
- [x] `CLAUDE.md`, `web/CLAUDE.md` and `docs/handover.md`
- [x] The 10 general skills in `.claude/skills/`
- [x] A venv in `api/.venv` from the locked list: `uv sync --project api --frozen`

---

### Task 2: The server says "ok"

**Files:**
- Exists: `api/pyproject.toml`, `api/uv.lock`, `api/Dockerfile` (target `dev`), `api/src/enclave/__init__.py`, `py.typed`, the service `api` in both Compose files
- Create: `api/src/enclave/config.py`, `health.py`, `main.py`
- Test: `api/tests/helpers.py`, `api/tests/unit/test_config.py`, `api/tests/unit/test_health.py`

**Interfaces:**
- Produces:

```python
# config.py
class Settings(BaseSettings):                      # frozen, hides wrong values in its errors
    enclave_env: Literal["dev", "prod"] = "prod"   # the strict one when nobody says anything
    enclave_version: str = "unknown"               # allowed: ^[0-9A-Za-z][0-9A-Za-z.+_-]{0,63}$
class SettingsError(RuntimeError): ...
def load_settings() -> Settings: ...

# health.py
type Check = Callable[[], Awaitable[bool]]
class HealthBody(BaseModel):
    status: Literal["ok", "not ok"]
    version: str
def overall(results: Sequence[bool]) -> Literal["ok", "not ok"]: ...            # TODO(human)
async def run_checks(checks: Sequence[Check], seconds: float = 2.0) -> list[bool]: ...
router: APIRouter                                  # GET /healthz

# main.py
def create_app(settings: Settings | None = None, checks: Sequence[Check] = ()) -> FastAPI: ...

# tests/helpers.py
async def get(app: FastAPI, url: str) -> httpx2.Response: ...
async def post(app: FastAPI, url: str, body: object) -> httpx2.Response: ...
```

- [x] **Step 1: Prove that Python 3.14 is right.** Feature 12 needs `zfec`, and that has no ready package for 3.14. It was built and tried in a container: it works.
- [x] **Step 2: Make the package, the image and the first Compose files.** The image builds. `ruff`, `mypy`, `bandit`, `pip-audit` and `pytest` start in it. Until the first test exists, `mypy` complains about the empty folder `tests`.
- [x] **Step 3: Write the failing tests.** The files hold a few more cases than this

```python
# test_health.py
SETTINGS = Settings(enclave_env="prod", enclave_version="0.1.0")

async def yes() -> bool: return True
async def no() -> bool: return False
async def breaks() -> bool: raise OSError("no connection for user anna")
async def never() -> bool: await asyncio.sleep(60); return True

@pytest.mark.parametrize(("results", "word"), [([], "ok"), ([True, True], "ok"), ([True, False], "not ok")])
def test_overall(results: list[bool], word: str) -> None:
    assert overall(results) == word

async def test_everything_is_fine() -> None:
    answer = await get(create_app(SETTINGS, checks=[yes]), "/api/v1/healthz")
    assert (answer.status_code, answer.json()) == (200, {"status": "ok", "version": "0.1.0"})

@pytest.mark.parametrize("bad", [no, breaks, never])
async def test_one_bad_part_and_no_word_about_which(bad: Check) -> None:
    start = time.monotonic()
    answer = await get(create_app(SETTINGS, checks=[yes, bad]), "/api/v1/healthz")
    assert (answer.status_code, answer.json()) == (503, {"status": "not ok", "version": "0.1.0"})
    assert time.monotonic() - start < 3

# test_config.py
def test_without_settings_the_strict_mode_is_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ENCLAVE_ENV", raising=False)
    assert load_settings().enclave_env == "prod"

@pytest.mark.parametrize(("name", "value"), [("ENCLAVE_ENV", "geheim"), ("ENCLAVE_VERSION", "1\r\nSet-Cookie: geheim=1")])
def test_a_wrong_setting_stops_the_start(name: str, value: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(SettingsError, match=name) as error:
        load_settings()
    assert "geheim" not in str(error.value)
```

- [x] **Step 4: See them fail.** Run: `docker compose run --rm api pytest -q`. Expected: errors with `No module named 'enclave.config'`.
- [x] **Step 5: Implement the interfaces.** Only `overall` waits for the owner
  - `run_checks` starts all checks at the same time. A check that raises or needs longer than `seconds` counts as `False`
  - `load_settings` turns pydantic's error into `SettingsError` with the names of the settings and what is allowed, never the value
  - `create_app` switches off `docs_url`, `redoc_url` and `openapi_url`, keeps the checks in `app.state.health_checks` and adds the router under `/api/v1`. Later features add their checks here
  - `overall` stays open for the owner, with this hint: "Python has a word that asks if everything in a list is true"
- [x] **Step 6: See them pass.** Run: `docker compose run --rm api pytest -q`, then `ruff check .`, `ruff format --check .` and `mypy` the same way. Expected: all green. This was seen with a test answer for `overall`. Until the owner's piece is there, 8 of the 16 tests fail.
- [x] **Step 7: Commit the owner's piece:** `Decide when the server is healthy`. The server itself is saved already.

---

### Task 3: Errors and logs that never show a name

**Files:**
- Create: `api/src/enclave/errors.py`, `logs.py`, `middleware.py`
- Modify: `api/src/enclave/main.py` (`create_app` sets up the log, the error handlers and the middleware)
- Test: `api/tests/unit/test_errors.py`, `api/tests/unit/test_logs.py`

**Interfaces:**
- Consumes: `Settings`, `create_app`, `get`, `post`
- Produces:

```python
# errors.py
class FieldError(BaseModel):
    loc: list[str | int]
    type: str
class ErrorBody(BaseModel):                        # empty fields are left out of the answer
    code: str
    ref: str | None = None
    fields: list[FieldError] | None = None
def error_place(exc: BaseException) -> str: ...    # "enclave.health:healthz": the last function inside enclave,
                                                   # or the last one at all when none is
def error_ref(exc: BaseException) -> str: ...      # "E-7Q4K"
def install_error_handlers(app: FastAPI) -> None: ...

# logs.py
SAFE_FIELDS: frozenset[str]    # event level time version request method route status ms ref kind place line hidden
def configure_logging(settings: Settings) -> None: ...

# middleware.py
class AnswerMiddleware:
    def __init__(self, app: ASGIApp, *, version: str) -> None: ...
```

| What happens | Status | Body |
| --- | --- | --- |
| Unknown address, wrong method | 404, 405 | `{"code": "not_found"}`, `{"code": "method_not_allowed"}` |
| Wrong input | 422 | `{"code": "validation_failed", "fields": [{"loc": ["body", "size"], "type": "int_parsing"}]}`, never what was typed |
| Any other error status, until a feature gives it an own code | the same | `{"code": "http_error"}`, never its text |
| A bug | 500 | `{"code": "internal_error", "ref": "E-7Q4K"}` |

Every answer has the headers `X-Enclave-Version` and `Cache-Control: no-store`.

- [x] **Step 1: Write the failing tests**

```python
# test_errors.py
async def test_a_bug_shows_a_code_and_never_its_text(capsys: pytest.CaptureFixture[str]) -> None:
    app = create_app(SETTINGS)
    @app.get("/api/v1/boom/{name}")
    async def boom(name: str) -> None: raise ValueError(f"could not open {name}")

    answer = await get(app, "/api/v1/boom/holiday.jpg?token=abc123")
    ref = answer.json()["ref"]
    assert (answer.status_code, answer.json()) == (500, {"code": "internal_error", "ref": ref})
    assert re.fullmatch(r"E-[0-9A-HJKMNP-TV-Z]{4}", ref)
    assert (answer.headers["x-enclave-version"], answer.headers["cache-control"]) == ("0.1.0", "no-store")

    log = "".join(capsys.readouterr())
    assert "holiday" not in log and "abc123" not in log
    lines = {line["event"]: line for line in map(json.loads, log.splitlines())}
    bug = lines["request_failed"]
    assert (bug["ref"], bug["kind"], bug["version"]) == (ref, "ValueError", "0.1.0")
    assert lines["request"]["route"] == "/api/v1/boom/{name}"

async def test_known_errors_have_the_same_shape() -> None:
    app = create_app(SETTINGS)
    @app.post("/api/v1/size")
    async def size(body: Size) -> None: ...        # class Size(BaseModel): size: int
    missing = await get(app, "/api/v1/nothing")
    assert (missing.status_code, missing.json()) == (404, {"code": "not_found"})
    assert missing.headers["x-enclave-version"] == "0.1.0"
    wrong = await post(app, "/api/v1/size", {"size": "holiday.jpg"})
    assert (wrong.status_code, wrong.json()) == (
        422, {"code": "validation_failed", "fields": [{"loc": ["body", "size"], "type": "int_parsing"}]})

def test_the_same_bug_keeps_its_code() -> None:    # caught(f, text) calls f(text) and returns its error
    assert error_ref(caught(open_a, "one")) == error_ref(caught(open_a, "two"))
    assert error_ref(caught(open_a, "one")) != error_ref(caught(open_b, "one"))

# test_logs.py
def test_only_fields_on_the_list_are_written(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(SETTINGS)
    structlog.get_logger().info("piece_stored", status=200, filename="holiday.jpg", email="anna@example.com")
    line = json.loads(capsys.readouterr().out)
    assert (line["status"], line["version"], line["hidden"]) == (200, "0.1.0", ["email", "filename"])
    assert line["time"].endswith("Z") and "holiday" not in str(line) and "anna" not in str(line)

@pytest.mark.parametrize("write", [
    lambda: structlog.get_logger().info("could not open holiday.jpg"),
    lambda: logging.getLogger("some.library").warning("could not open holiday.jpg"),
])
def test_free_text_is_never_written(write: Callable[[], None], capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(SETTINGS)
    write()
    out = capsys.readouterr().out
    assert len(out.splitlines()) == 1 and "holiday" not in out

async def test_a_good_health_check_is_quiet(capsys: pytest.CaptureFixture[str]) -> None:
    await get(create_app(SETTINGS), "/api/v1/healthz")
    assert capsys.readouterr().out == ""
```

- [x] **Step 2: See them fail.** Run: `docker compose run --rm api pytest -q`. Expected: `No module named 'enclave.errors'`.
- [x] **Step 3: Implement**
  - The code of a bug comes from its type and its place, not from its text or line. So the same bug keeps its code in the next version:

```python
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"      # no I, L, O, U: easy to read out loud
digest = hashlib.sha256(f"{type(exc).__module__}.{type(exc).__qualname__}@{error_place(exc)}".encode()).digest()
number = int.from_bytes(digest[:4])
ref = "E-" + "".join(ALPHABET[(number >> shift) & 31] for shift in (15, 10, 5, 0))
```

  - `AnswerMiddleware` is a plain ASGI class and the outermost one. It catches the bug itself and does not raise it again, because uvicorn would then write the full text of the error into the log. Only when the answer has already started, it raises again. Streams come in feature 12 and get their own test
  - One line `request` for each request: a random `request` id, `method`, `route`, `status`, `ms`. The route is the pattern in `scope["route"].path`, never the real address. For a route from a router it has no `/api/v1` in front (FastAPI since 0.137). Without a route it is `null`. A health check that is ok writes no line
  - The guest list: a field that is not in `SAFE_FIELDS` is dropped, and its name goes into `hidden`, sorted. An own event must look like `piece_stored` (`^[a-z][a-z0-9_]*$`), or it becomes `hidden_text`. A message of another library becomes `library_message` with the library's name in `place`. Only `uvicorn.error` keeps its text, and it goes through the same pipe
  - `prod`: one JSON object for each line, no traceback. `dev`: coloured lines, and the full traceback of a bug, because there is only test data
- [x] **Step 4: See them pass.** Run: `docker compose run --rm api pytest -q`, `ruff check .`, `ruff format --check .`, `mypy`. Expected: all green.
- [x] **Step 5: Commit:** `Give every error a code and keep names out of the log`

---

### Task 4: All parts start together

**Files:**
- Exists: `docker/dev_secrets.py`, `docker/check_compose.py`, their tests, `.env.example`, the services `postgres`, `redis`, `mailpit` and `tools`, `README.md`
- Modify: `README.md`

**Interfaces:**
- Consumes: the service `api`
- Produces: `docker compose up -d --wait` with 4 healthy parts, the service `tools`, `check_compose.problems(config: dict[str, Any]) -> list[str]`, `dev_secrets.make_missing(folder: Path) -> list[str]`, the secret `postgres_password`

| Service | On your PC | Data |
| --- | --- | --- |
| `postgres`, user and database `enclave` | `127.0.0.1:5434` | volume `pgdata` at `/var/lib/postgresql`. PostgreSQL 18 moved it there |
| `redis` | `127.0.0.1:6380` | volume `redisdata` |
| `mailpit` | `127.0.0.1:8025`. Port 1025 stays inside | none |
| `api` waits until `postgres` and `redis` are healthy | nothing | none |
| `tools`: small scripts without network, profile `tools` | nothing | sees `./docker` read-only and `./secrets` |

- [x] **Step 1: Write the failing tests** for both scripts. They use `unittest`, because the `tools` image has no packages.
- [x] **Step 2: Write both scripts.** 11 tests pass. A new secret file gets its name into `NAMES` in `dev_secrets.py`.
- [x] **Step 3: Write the services of the table.** Every port on the PC comes from a setting with a default (`.env.example`).
- [x] **Step 4: Start it together with the server**

  Run: `docker compose up --build -d --wait api mailpit`, then `docker compose ps`
  Expected: `api`, `postgres`, `redis` and `mailpit` are `healthy`.

- [x] **Step 5: Check what must hold.** The first four were checked on 2026-12-31. The last one needs the server

| Do | Seen or expected |
| --- | --- |
| `check_compose.py` on all files, and on `compose.yaml` alone, also from PowerShell | seen: ends with 0, the name is `enclave-dev` both times |
| `ENCLAVE_DB_PORT=5555` in `.env`, start, then remove it again | seen: PostgreSQL is at 5555, then at 5434 again |
| Start a new database without `secrets/postgres_password` | seen: Docker warns with the name of the file, makes an empty folder in its place, and PostgreSQL ends. The three steps in `README.md` repair it |
| Make a table, `docker compose down`, start again | seen: the table is still there |
| Change a text in `health.py` and save | expected: `docker compose logs api` shows a reload within 3 seconds |

- [x] **Step 6: Bring `README.md` up to date.** The first start is now 2 commands with `docker compose up`, and the server's commands from `docs/spec/08-dev-environment.md` section 4 join the list.
- [x] **Step 7: Commit:** `Start database, queue, test mailbox and server with one command`

---

### Task 5: Your menu and top bar

**Files:**
- Exists: `web/package.json`, `package-lock.json`, `.npmrc`, `Dockerfile` (target `dev`), `docker-dev.sh`, `vite.config.ts`, `tsconfig.json`, `src/test/setup.ts`, the service `web`
- Create: `web/index.html`, `eslint.config.js`, `public/favicon.svg`, `src/main.tsx`, `src/styles/index.css`, `src/styles/tokens.css`, `src/ui/Logo.tsx`, `IconButton.tsx`, `Meter.tsx`, `src/shell/Shell.tsx`, `SideMenu.tsx`, `TopBar.tsx`, `sample-data.ts`
- Test: `web/src/shell/SideMenu.test.tsx`, `web/src/shell/TopBar.test.tsx`, `web/src/test/lint-rules.test.ts`

**Interfaces:**
- Produces:

```ts
export type PageId = 'files' | 'recent' | 'starred' | 'shared' | 'bin' | 'pool' | 'security' | 'activity';
export type SideMenuProps = {
  active: PageId;
  counts: Partial<Record<PageId, number>>;
  locksIn: string;
  pool: { percent: string; used: string; total: string; accounts: string; poolShare: number; primaryShare: number };
};
export function SideMenu(props: SideMenuProps): React.JSX.Element;
export function TopBar(props: { unreadAlerts: number }): React.JSX.Element;
export function Shell(props: { trail: string; title: string; children: React.ReactNode }): React.JSX.Element;
export const sample: Omit<SideMenuProps, 'active'> & { unreadAlerts: number };
```

The numbers behind the approved pictures `SideMenu`, `TopBar` and `Files`. All other colours are in `05-frontend.md` section 7:

| Part | Values |
| --- | --- |
| Page | padding and gap 20, menu 230 wide, below 850 the menu goes on top. Background `radial-gradient(520px 420px at 0% 0%, rgba(45,212,191,.2), transparent 70%), radial-gradient(760px 800px at 100% 45%, rgba(99,102,241,.2), transparent 70%), radial-gradient(700px 380px at 50% 100%, rgba(56,189,248,.1), transparent 70%), #070b16` |
| Menu | glass, padding 20 and 14, gap 16, corner 24, with a glow in the corner: `radial-gradient(260px 240px at 0% 0%, rgba(45,212,191,.2), transparent 75%)` |
| Logo | 34 px, teal, stroke 1.6, path `M12 2 3.5 5.5v7c0 5.5 3.7 8.5 8.5 10 4.8-1.5 8.5-4.5 8.5-10v-7zM12 12.5a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM12 12.5V16`. The same shape is the favicon |
| Vault box | border `rgba(94,234,212,.3)`, background `rgba(94,234,212,.09)`, corner 14, title `#8af2e1` |
| Entry | 44 high, corner 12, gap 12, weight 500, text `#c3cbdb`, icon `#a9b4c8`. Active: border `rgba(255,255,255,.14)`, background `rgba(255,255,255,.08)`, white text, teal icon |
| Number | at least 24 wide, corner 8, 12 px bold. Links `#d5dcff` on `rgba(165,180,252,.2)`, security `#fdba74` on `rgba(251,146,60,.17)`, activity `#fda4af` on `rgba(251,113,133,.17)` |
| Pool box | corner 16, bar 7 high: `#2dd4bf` 39.7 %, gap 2, `#a5b4fc` 5.4 % |
| Top bar | glass, padding 10, corner 20. Search 44 high, corner 12, `rgba(3,6,16,.5)`. Alert dot 8 px, `#fb7185` |

- [x] **Step 1: Make the package and the container.** The packages install in Docker, Vite answers at `http://localhost:5173`, `/api` goes to the server, and `npm run typecheck` is clean. `docker-dev.sh` installs the packages again only when `package-lock.json` has changed: tried with a restart (no) and a changed file with `up --build` (yes).
- [x] **Step 2: Write the failing tests**

```tsx
test('the menu has the entries of the picture, in this order', () => {
  render(<SideMenu active="files" {...sample} />);
  const menu = within(screen.getByRole('navigation', { name: 'Main menu' }));
  expect(menu.getAllByRole('link').map((link) => link.textContent)).toEqual([
    'All files', 'Recent', 'Starred', 'Shared links3', 'Recycle bin', 'Main pool', 'Security center1', 'Activity & alerts7']);
  expect(menu.getByRole('link', { name: 'All files' })).toHaveAttribute('aria-current', 'page');
  expect(menu.getByRole('link', { name: 'Recent' })).toHaveAttribute('aria-disabled', 'true');
  expect(menu.getByRole('button', { name: 'Lock vault now' })).toBeInTheDocument();
  for (const text of ['Vault unlocked', 'Auto-locks in 14:32', '45%', '26.6 GB', '5 free accounts']) expect(menu.getByText(text)).toBeInTheDocument();
});

test('the top bar has search, alerts and account', () => {
  render(<TopBar unreadAlerts={2} />);
  expect(screen.getByRole('searchbox', { name: 'Search your vault' }))
    .toHaveAttribute('placeholder', 'Search your vault. It runs on this device, never on the server.');
  expect(screen.getByRole('button', { name: 'Alerts, 2 unread' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Account menu' })).toBeInTheDocument();
});

// lint-rules.test.ts, runs in the environment "node"
test.each([
  ["localStorage.setItem('a', 'b')", 'no-restricted-globals'], ["window.sessionStorage.clear()", 'no-restricted-properties'],
  ["indexedDB.open('a')", 'no-restricted-globals'], ["eval('1')", 'no-eval'], ["new Function('1')", 'no-new-func'],
  ["export const a = <p dangerouslySetInnerHTML={{ __html: 'x' }} />", 'no-restricted-syntax'],
])('the code checker refuses %s', async (code, rule) => {
  const [result] = await new ESLint().lintText(code, { filePath: 'src/main.tsx' });
  expect(result?.messages.map((message) => message.ruleId)).toContain(rule);
});
```

  Run: `docker compose up -d web` (without `--wait`: there is no page yet, so `web` is not healthy), then `docker compose exec web npm test`. Expected: it fails, because `./SideMenu` does not exist.

- [x] **Step 3: Implement**
  - `tokens.css` holds every value of `05-frontend.md` section 7 and of the table above in one `@theme` block. It starts with `--color-*: initial`, so Tailwind's own colours don't exist. The fonts are `Inter Variable`, `Space Grotesk Variable` and `JetBrains Mono Variable`
  - Glass is `rgba(17,23,40,.55)` with `blur(25px) saturate(140%)`, and solid `rgba(17,23,40,.92)` where a browser can't blur
  - Icons come from `lucide-react`, only the logo is our own
  - An entry without a page is `<a role="link" aria-disabled="true">` without an address
  - ESLint: `strictTypeChecked` of typescript-eslint, the React hooks rules, and the bans of the test. In tests, `!` is allowed. The rule that features never import each other comes with the first feature folder, in feature 3
- [x] **Step 4: See them pass.** Run: `docker compose exec web npm test`, `npm run lint`, `npm run typecheck`. Expected: all green.
- [x] **Step 5: Check it by hand,** after `docker compose up -d --wait`: now all 5 parts are healthy

| Do | Expected |
| --- | --- |
| Open `http://localhost:5173` | The menu and the top bar look like `docs/spec/design/SideMenu.png` and `TopBar.png` |
| `curl.exe -s http://localhost:5173/api/v1/healthz` | `{"status":"ok","version":"dev"}` |
| `curl.exe -i --http1.1 -H "Connection: Upgrade" -H "Upgrade: websocket" -H "Sec-WebSocket-Version: 13" -H "Sec-WebSocket-Key: dGVzdHRlc3R0ZXN0dGVzdA==" http://localhost:5173/api/v1/ws` | `403` from the API. There is no such route yet, but the call got through the proxy |
| Change a word in `SideMenu.tsx` and save | The page shows it without a reload |

- [x] **Step 6: Commit:** `Add the page with the approved menu and top bar`

---

### Task 6: The card that shows if the server runs

**Files:**
- Create: `web/src/shell/use-health.ts`, `badge.ts`, `ServerCard.tsx`, `web/src/ui/StatusBadge.tsx`
- Modify: `web/src/main.tsx`
- Test: `web/src/shell/use-health.test.tsx`, `badge.test.ts`, `ServerCard.test.tsx`

**Interfaces:**
- Consumes: `Shell`, `GET /api/v1/healthz`
- Produces:

```ts
export type Health = { state: 'checking' } | { state: 'up' | 'not-ready'; version: string } | { state: 'no-answer' };
export const ASK_EVERY_MS = 10_000;     // counted from the end of the last question
export const GIVE_UP_MS = 3_000;
export function useHealth(): Health;
export type Tone = 'idle' | 'ok' | 'warn' | 'bad';
export function badgeFor(state: Health['state']): { text: string; tone: Tone };      // TODO(human)
export function StatusBadge(props: { tone: Tone; children: string }): React.JSX.Element;    // role="status"
export function ServerCard(): React.JSX.Element;
```

| The server answers | State | Badge | Line under "Server" |
| --- | --- | --- | --- |
| nothing yet | `checking` | "Checking", idle, grey | "Asking the server" |
| 200 with `status` "ok" | `up` | "Running", ok, teal | "Version dev" |
| 503 with `status` "not ok" | `not-ready` | "Not ready", warn, orange | "Version dev. One of its parts has a problem." |
| anything else, an error, or nothing for 3 seconds | `no-answer` | "No answer", bad, rose | "This page works, but the server behind it does not answer." |

- [x] **Step 1: Write the failing tests** with a fake clock and a fake `fetch`. `answer(status, body)` makes a `Response`, `pass(ms)` moves the clock inside `act`

```tsx
test.each([
  [answer(200, '{"status":"ok","version":"dev"}'), { state: 'up', version: 'dev' }],
  [answer(503, '{"status":"not ok","version":"dev"}'), { state: 'not-ready', version: 'dev' }],
  [answer(500, 'Internal Server Error'), { state: 'no-answer' }],
  [answer(200, '<!doctype html>'), { state: 'no-answer' }],
  [answer(200, '{}'), { state: 'no-answer' }],
])('it understands the answer', async (response, health) => {
  fetchMock.mockResolvedValue(response);
  const { result } = renderHook(() => useHealth());
  expect(result.current).toEqual({ state: 'checking' });
  await pass(0);
  expect(result.current).toEqual(health);
});

test('it recovers without a reload', async () => {
  fetchMock.mockRejectedValueOnce(new TypeError('down')).mockResolvedValue(answer(200, '{"status":"ok","version":"dev"}'));
  const { result } = renderHook(() => useHealth());
  await pass(0);
  expect(result.current).toEqual({ state: 'no-answer' });
  await pass(ASK_EVERY_MS);
  expect(result.current).toEqual({ state: 'up', version: 'dev' });
});

test('a server that hangs counts as no answer', async () => {
  fetchMock.mockImplementation((_url, init) => new Promise((_, fail) => init.signal.addEventListener('abort', () => fail(init.signal.reason))));
  const { result } = renderHook(() => useHealth());
  await pass(GIVE_UP_MS);
  expect(result.current).toEqual({ state: 'no-answer' });
});

test('it stops asking when the page is left', async () => {
  fetchMock.mockResolvedValue(answer(200, '{"status":"ok","version":"dev"}'));
  const { unmount } = renderHook(() => useHealth());
  await pass(0);
  unmount();
  await pass(60_000);
  expect(fetchMock).toHaveBeenCalledTimes(1);
});
```

  `badge.test.ts` checks the four rows of the table. `ServerCard.test.tsx` checks title, badge and line for `up` and `no-answer`.

- [x] **Step 2: See them fail.** Run: `docker compose exec web npm test`. Expected: `./use-health` does not exist.
- [x] **Step 3: Implement**
  - `useHealth` asks with `fetch('/api/v1/healthz', { cache: 'no-store', signal })` and gives up with an `AbortController` and `setTimeout`. The fake clock can't move `AbortSignal.timeout`. This is the only hand-written `fetch`: feature 2 replaces it with the generated client
  - `badgeFor` stays open for the owner, with this hint: "One `switch` with four cases. The table is in the test"
  - `main.tsx` shows `<Shell trail="Vault › All files" title="All files"><ServerCard /></Shell>`. The card looks like the picture in section 1
- [x] **Step 4: See them pass.** Run: `docker compose exec web npm test`, `npm run lint`, `npm run typecheck`. Expected: all green.
- [x] **Step 5: Try it.** `docker compose stop api`: the card says "No answer" after 13 seconds at most. `docker compose start api`: it says "Running" again without a reload.
- [x] **Step 6: Commit:** `Show on the page if the server runs`

---

### Task 7: The real build, with the strict page rules

**Files:**
- Create: `Caddyfile`, `compose.prod.yaml`, `web/playwright.config.ts`, `web/e2e/shell.spec.ts`
- Modify: `api/Dockerfile` (target `prod`), `web/Dockerfile` (targets `build`, `prod`, `e2e`), `README.md`

**Interfaces:**
- Consumes: `create_app`, the finished page
- Produces: the project `enclave-check` at `http://localhost:8090`, the setting `ENCLAVE_HOST`, the build argument `ENCLAVE_VERSION` (default `check`), the service `e2e`

| Part | Decision |
| --- | --- |
| `api`, target `prod` | No uv, no compilers, user 10001, `ENCLAVE_ENV=prod`. Command: `uvicorn enclave.main:create_app --factory --host 0.0.0.0 --port 8000 --no-access-log --no-server-header` |
| `web`, target `prod` | The Caddy image with the built files in `/srv` and the `Caddyfile`, user 1000. It is healthy when its page answers, and `e2e` waits for that |
| `web`, target `e2e` | The Playwright image. It must have the same version as `@playwright/test` |
| `compose.prod.yaml` | `name: enclave-check`. For `api` and `caddy`: `read_only: true`, `cap_drop: [ALL]`, `security_opt: ["no-new-privileges:true"]`, `tmpfs` only for `/tmp`, and for Caddy also `/config` and `/data` |
| `e2e` | Profile `e2e`, `network_mode: "service:caddy"`. So the robot browser opens `http://localhost:8080`. Browsers treat `localhost` as safe without HTTPS, and later features need that. Results go to `web/e2e-results/` |
| `Caddyfile` | Plain HTTP on port 8080, because on your PC Tailscale does the HTTPS later. `admin off`, `auto_https off`, `persist_config off` |

| Request | Answer |
| --- | --- |
| `/api/*` | passed on to `api:8000` |
| `/assets/` and a file that exists | the file, `Cache-Control: public, max-age=31536000, immutable` |
| `/assets/` and a missing file | 404 without `immutable`, never the page |
| every other address | the file or `index.html`, `Cache-Control: no-cache` |
| any other host name than `ENCLAVE_HOST` | 421. So a web page that you visit can't talk to the port inside your PC |

Headers on every answer: `Strict-Transport-Security: max-age=31536000`, `Cross-Origin-Opener-Policy: same-origin`, `Cross-Origin-Resource-Policy: same-origin`, `Referrer-Policy: no-referrer`, `X-Content-Type-Options: nosniff`, `Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), publickey-credentials-get=(self), publickey-credentials-create=(self)`, no `Server`, and this CSP from `05-frontend.md` section 9:

```text
default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self'; img-src 'self' blob:; media-src 'self' blob:; connect-src 'self'; worker-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'; require-trusted-types-for 'script'
```

- [x] **Step 1: Write the failing test `web/e2e/shell.spec.ts`**

```ts
test('the page works under the strict rules', async ({ page, baseURL }) => {
  const problems: string[] = [];
  page.on('console', (message) => { if (message.type() === 'error') problems.push(message.text()); });
  page.on('pageerror', (error) => problems.push(error.message));
  page.on('request', (request) => { if (!request.url().startsWith(baseURL!)) problems.push(request.url()); });
  await page.goto('/');
  await expect(page.getByRole('status')).toHaveText('Running');
  await expect(page.getByText('Version check')).toBeVisible();
  const fonts = await page.evaluate(() => [...document.fonts].filter((f) => f.status === 'loaded').map((f) => f.family.replaceAll('"', '')));
  expect(fonts).toEqual(expect.arrayContaining(['Inter Variable', 'Space Grotesk Variable']));
  const stored = await page.evaluate(async () =>
    [localStorage.length, sessionStorage.length, (await indexedDB.databases()).length, (await caches.keys()).length]);
  expect(stored).toEqual([0, 0, 0, 0]);
  expect(problems).toEqual([]);
  await page.getByRole('navigation', { name: 'Main menu' }).screenshot({ path: 'e2e-results/SideMenu.png' });
  await page.getByRole('banner').screenshot({ path: 'e2e-results/TopBar.png' });
});

test('everybody can use it', async ({ page }) => {
  await page.goto('/');
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
});

test('the web server answers as decided', async ({ request }) => {
  const home = await request.get('/recent');
  expect(home.status()).toBe(200);
  expect(home.headers()).toMatchObject({ 'content-security-policy': CSP, 'cache-control': 'no-cache', 'referrer-policy': 'no-referrer',
    'cross-origin-opener-policy': 'same-origin', 'cross-origin-resource-policy': 'same-origin', 'x-content-type-options': 'nosniff' });
  expect(home.headers()['server']).toBeUndefined();
  const script = /\/assets\/[^"]+\.js/.exec(await home.text())![0];
  expect((await request.get(script)).headers()['cache-control']).toBe('public, max-age=31536000, immutable');
  expect((await request.get(`${script}.map`)).status()).toBe(404);        // no public source maps
  const gone = await request.get('/assets/gone.js');
  expect(gone.status()).toBe(404);
  expect(gone.headers()['cache-control'] ?? '').not.toContain('immutable');
  expect((await request.get('/api/v1/healthz')).headers()['x-enclave-version']).toBe('check');
  expect(await statusFor('evil.example')).toBe(421);       // node:http with its own Host header
});
```

- [x] **Step 2: See it fail.** Run: `docker compose -f compose.yaml -f compose.prod.yaml run --rm --build e2e`. Expected: there is no `compose.prod.yaml` yet.
- [x] **Step 3: Implement the tables above.** If axe can't run under the strict CSP, only the test "everybody can use it" may use `bypassCSP`.
- [x] **Step 4: See it pass**

  Run: `docker compose -f compose.yaml -f compose.prod.yaml up --build -d --wait`, then `docker compose -f compose.yaml -f compose.prod.yaml run --rm --build e2e`
  Expected: 3 passed.

- [x] **Step 5: Check the rest**

| Do | Expected |
| --- | --- |
| `docker compose -f compose.yaml -f compose.prod.yaml --profile "*" config --format json \| docker compose run --rm -T tools python /docker/check_compose.py` | ends with 0 |
| `docker compose -f compose.yaml -f compose.prod.yaml logs --no-log-prefix --no-color api` | every line is one JSON object with `version` |
| `docker compose -f compose.yaml -f compose.prod.yaml exec api id -u` | `10001` |
| Compare `SideMenu.png` and `TopBar.png` in `web/e2e-results/` with the same names in `docs/spec/design/` | same look |
| `docker compose -f compose.yaml -f compose.prod.yaml down -v`, then `docker volume ls` | only the volumes of `enclave-check` are gone. Those of `enclave-dev` and of the other projects are still there |

- [x] **Step 6: Commit:** `Build the real version and test it under the strict page rules`

---

### Task 8: GitHub, the note, and a last look together

**Files:**
- Create: `.github/workflows/checks.yml`, `.github/dependabot.yml`, `docs/features/01-docker-stack.md`
- Modify: `README.md` (the list "All checks")

**Interfaces:**
- Consumes: all commands of the tasks before
- Produces: the check `checks` on every push

- [x] **Step 1: Write `checks.yml`**
  - It runs on every push, once a week and by hand. Not on `pull_request` too: everything would run twice and use the free minutes twice
  - `permissions: contents: read`, `runs-on: ubuntu-26.04`, `timeout-minutes: 20`, an older run of the same branch is stopped. Checkout with `persist-credentials: false`. No secrets are stored at GitHub
  - `web/e2e-results/` is kept for 7 days when something failed
  - It runs these commands in this order. The same list is in `README.md`, so they run on your PC too:

```bash
docker compose run --rm tools python /docker/dev_secrets.py
docker compose up --build -d --wait
docker compose run --rm tools python -m unittest discover -s /docker
docker compose --profile "*" config --format json | docker compose run --rm -T tools python /docker/check_compose.py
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

- [x] **Step 2: Write `dependabot.yml`:** once a week, `cooldown: default-days: 3`, small updates in one group for each kind: `uv` in `/api`, `npm` in `/web`, `docker` in `/api` and `/web`, `docker-compose` and `github-actions` in `/`.
- [x] **Step 3: Run the whole list on the PC.** Expected: every command ends with 0.
- [x] **Step 4: Write `docs/features/01-docker-stack.md`** with the template of `07-build-plan.md`. It also names everything that differs from the spec (section 5 of this plan). Commit: `Check every change on GitHub, and add the note for feature 1`.
- [x] **Step 5: Go through it with the owner** (2026-12-31: the owner looked at the page and is fine with it)
  - `docker compose up`, open the page, the card says "Running"
  - compare the menu and the top bar with the approved pictures
  - stop the server and start it again, and watch the card
  - change "Private cloud vault" in the code, save, look, change it back
  - press Tab: a teal ring shows where you are
  - open the test mailbox

### After the last box: the first push (D32)

It is done when `git branch -r` shows `origin/dev` with this feature in it.

1. Push `dev` first: the first branch on an empty GitHub repository becomes its default branch. Check it: `https://api.github.com/repos/akashkalamulla/Enclave` says `"default_branch": "dev"`. If not, the owner changes it on GitHub: Settings, General, Default branch.
2. Push `feature/01-docker-stack`, and wait for green checks. This is the first run on Linux. Then correct the first open point in the note `docs/features/01-docker-stack.md`.
3. Prove that the checks really check: push one broken test on a second branch, see it turn red, and delete that branch.
4. Merge into `dev`, push it, and wait for green.
5. After the owner's yes, `production` gets the same commit.
