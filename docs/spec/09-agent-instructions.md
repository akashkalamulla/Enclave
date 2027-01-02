# 09 · Instructions for AI coding agents

These instructions are for any AI tool helping to build Enclave (Claude Code, Cursor, Copilot, Gemini, Codex or others). The owner is building this **to learn**, feature by feature. Your job is to help build each feature correctly **and** to make sure the owner understands it.

## 1. Sources of truth (in priority order)

1. **The non-negotiables** (§2 below and `00-README.md`). They win every conflict.
2. **`02-security-model.md`**: key hierarchy, formats, sign-in rules.
3. **`11-open-questions.md`**: the canonical resolution of every known inconsistency.
4. `04-backend.md`, `05-frontend.md`, `06-ui-screens.md`, `07-build-plan.md`, `08-dev-environment.md`.
5. `docs/2026-12-28-main-pool-design.md`: the full rules for placing, moving and repairing files. `04-backend.md` §4 is the short version. If the two ever differ, ask the owner.
6. The UI design pictures (`docs/spec/design/*.png`) for layout and copy. They are named like the boards on the canvas.

If something isn't covered, **ask the owner**. Don't invent features, routes or settings that aren't in the spec. Items marked **(proposed)** may be refined. Note any change in the feature's `docs/features/` file.

## 2. Non-negotiables

1. The server, workers, database and cloud providers **never** see plaintext contents, file or folder names, Recent history, the passphrase, the vault key or file keys. All of that is encrypted and decrypted **only in the browser's crypto Web Worker**, and the page reaches it only through `web/src/crypto/client.ts`.
2. **Nothing key-shaped or decrypted** goes into `localStorage`, `sessionStorage`, IndexedDB, any cache or any log.
3. **There is no single-factor sign-in path.** That means passkey, or password **and** TOTP together, then new-device approval, then the passphrase in the browser.
4. Every security-relevant action writes an **audit event in the same transaction**. The audit table is INSERT-only. One exception (D39): tries to sign in from addresses without a place in the log are counted in the same transaction, and the log gets one joint entry for them.
5. **Risky actions require step-up** (a passkey within 5 minutes).
6. **Secrets come from files in `secrets/`**, never from code, git, environment variables or the database.
7. **Never log** secrets, tokens, cookies, passwords, emails or names.
8. **No single account loss may lose a file,** except a file whose backup the owner turned off, after the screen said what that means. Every piece or copy of a segment goes to a different account, and at most one of them to MEGA. Every move writes and verifies before it deletes. Only `plan_places` decides where a part goes.
9. **One feature at a time**, in the order of `07-build-plan.md`: first the backend of all features, then the screens (D31). Touch nothing outside the current feature. Nothing gets into `production` before the owner tested it in `dev` (D32). Everything runs in Docker.

## 3. Workflow for each feature

1. **Read** the feature in `07-build-plan.md` and every section it references.
2. **Explain first, in plain words,** before writing code: the logic, how it fits the features already built, and the security reasoning. The owner is learning, so make it a short lesson.
3. **Propose a plan:** the files to add or change, the migration, the routes (with auth), and the tests you'll write first. In the backend round, also compare the routes with the approved screens. Wait for approval.
4. **Tests first** for anything touching sign-in, crypto, placement or the audit log.
5. **Build** in small steps. Where the owner asks to learn hands-on, leave small, well-scoped `TODO(human)` pieces with hints instead of writing everything.
6. **Run** inside Docker the whole list "All checks" in `README.md`.
7. **Verify by hand** with the owner: with `api/tests/try_it.py`, Mailpit and `psql`, and with the screens in the browser and on the phone.
8. **Walk the owner through it** from the button click (or the request) to the database row, one file at a time.
9. **Write `docs/features/NN-name.md`** (template in `07-build-plan.md`) and commit on the feature branch. Then the branch goes to `dev`, and after the owner's test to `production` (D32).

## 4. Coding standards

**Python (api/)**

- Python 3.12+, fully typed, `mypy --strict` clean, `ruff` formatting and lint.
- FastAPI routers per feature folder; Pydantic v2 models for every request and response, with `extra="forbid"` on request models.
- Async everywhere: SQLAlchemy 2.0 async sessions, `httpx.AsyncClient`, no blocking I/O in request paths.
- Security checks are dependencies (`current_session`, `require_step_up`, `require_folder_passkey`, `rate_limit`), not inline `if`s. Only the counting of a try (`counted_try`, D39) stands in the route: a request with a wrong form must not cost a try.
- All security events go through `record_event()`.
- Errors use the conventions in `03-architecture.md` §5. A generic message for auth failures, never which check failed.
- Use `secrets`/`os.urandom` for randomness. Compare secrets with `hmac.compare_digest`.
- Use structlog with a scrubbing processor. Never log request bodies on auth, upload or share routes.

**TypeScript (web/)**

- `strict` TypeScript, ESLint with import-boundary rules (features never import other features; only `crypto/client.ts` imports the worker).
- Server data via the generated client + TanStack Query. **Never hand-write fetch calls** for API routes, and never edit `src/api/`.
- UI only from `src/ui/` components and design tokens: no one-off colours or sizes. Accessible by default: labels, focus, 44 px targets, `fieldset`/`legend` for groups, never `role`/`onClick` on a `div`.
- Names and user content are rendered as text only. No `dangerouslySetInnerHTML`, `eval` or `new Function`.
- Crypto only via WebCrypto + hash-wasm inside the worker. Randomness only via `crypto.getRandomValues`.

## 5. Common mistakes to avoid in this project

| Don't | Do |
| --- | --- |
| Encrypt cloud credentials with the vault key (the UI copy says this, and it's wrong) | Envelope-encrypt them with the **server key**: background jobs run while the owner is signed out |
| Store the vault key, file keys or the passphrase anywhere persistent "for convenience" | Keep them only in the worker's memory; a refresh means unlocking again |
| Search file names on the server | Build the search index in the browser after decrypting (`GET /folders/tree` + lists) |
| Return "wrong password" versus "wrong code" versus "country blocked" | Return one generic message; record the real reason only in the audit log |
| Accept the password and then ask for TOTP in a way that reveals the password was right | Check both before any success signal; the same "no" for everything; correct password + 3 wrong codes in a row fires the **tripwire** (D36) |
| Count a wrong try after the calculation, or in Redis | Count it in PostgreSQL **before** the calculation, and take it back when it was right. Otherwise 50 tries at the same moment all get through (D39) |
| Let the numbers on the page (tries left, how long the lock lasts) depend on what was wrong | They depend only on the address (D39) |
| Show a protection that is not built yet, like the country check | Leave it out until it exists (D39) |
| Use bearer tokens in `localStorage` | Use an `HttpOnly` `Secure` `SameSite=Strict` cookie + CSRF header |
| Delete the old piece, then upload the new one | Write the new piece, verify its hash, update the DB, **then** delete the old one |
| Put 2 parts of the same segment on one account, or 2 of them on MEGA | Every part on a different account, at most one on MEGA. Only `plan_places` picks accounts, never a second piece of code |
| Use another account when the chosen one is full | Refuse, and say how much room is missing |
| Start a repair by itself when an account stops answering | Alert the owner and wait. The owner starts the repair (D28) |
| Bind chunk AAD to the file id and index only | Add the **is-last flag** (truncation protection) |
| Use `Math.random`, home-made crypto or extra crypto libraries | WebCrypto + hash-wasm; `secrets` on the server |
| Add a "vault unlocked" server dependency | The server can't know; it guards sessions, step-up and folder passkeys |
| Skip step-up on "small" settings changes | Every security, bin, share-default, storage-rule and account change needs step-up. Only adding a file with a choice, previews, and pause and resume don't |
| Cache API responses or decrypted files in the service worker | Cache only the app shell |
| Put push notification text with file names | Event type + id only |
| Use testcontainers or install services on the host | Use the Compose Postgres/Redis (`enclave_test` DB) inside containers |
| Invent new features (versioning, thumbnails, multi-user) | Check `11-open-questions.md`, then ask |

## 6. Root `CLAUDE.md` / `AGENTS.md` starter

The file is in the repository now: `CLAUDE.md` at the root. **That file counts.** The text here only shows how it started.

```markdown
# Enclave

Personal zero-knowledge cloud vault (FastAPI + React, Docker). Spec: docs/plan.md. Finished features: docs/features/.

## Never break these
- The server never sees plaintext, file names or unwrapped keys. All file and name encryption happens in web/src/crypto (Web Worker).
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
- One feature at a time, in the order of docs/plan.md (07-build-plan). Nothing outside the current feature.
- Explain the logic before writing code; propose a plan and wait for approval.
- Tests first for anything touching sign-in, crypto, placement or the audit log.
- Everything runs in Docker: docker compose exec api ... / docker compose exec web ...
  Never install packages on the host.
- Done = tests pass, ruff + mypy --strict + eslint + tsc clean, works in the browser,
  API client regenerated, docs/features/NN-name.md written.

## Commands
- Start: docker compose up --build
- API tests: docker compose exec api pytest
- Lint: docker compose exec api ruff check . && docker compose exec api mypy src
- Web tests: docker compose exec web npm test
- Types and lint (web): docker compose exec web npm run typecheck && docker compose exec web npm run lint
- E2E: docker compose exec web npx playwright test
- API client: docker compose exec web npm run gen:api
- Migrations: docker compose exec api alembic upgrade head
```

## 7. `web/CLAUDE.md` starter (frontend rules)

This file is in the repository too, and it counts, not the text here.

```markdown
# web/ — Enclave frontend

React 19 + Vite 8 single-page app. Plan: docs/frontend-plan.md. Designs: docs/design/.

## Never break these
- Keys and plaintext stay in src/crypto/worker.ts. The page reaches it only through src/crypto/client.ts.
- Nothing key-shaped or decrypted goes into localStorage, sessionStorage, IndexedDB, any cache or any log.
- No dangerouslySetInnerHTML, eval, new Function, third-party scripts or CDNs.
- File and folder names are always rendered as text, never as markup.
- src/api/ is generated by npm run gen:api. Never edit it by hand.
- A feature never imports from another feature.

## How we work
- Build each screen from its design picture, using tokens and src/ui components. No one-off colours or sizes.
- Every new screen gets a component test with MSW and a path in an e2e test.
- Any crypto change needs known-answer tests in src/crypto/vectors/.
```

## 8. The text to start a session with

It is in `docs/prompts/`. For the backend round: `docs/prompts/backend.md`, the same text for every feature.

## 9. If you are Claude Code (optional tips)

- Start each feature on a new branch and run `/clear`, so earlier work doesn't crowd the context.
- Use **plan mode** first (press Shift+Tab until the status bar shows plan mode, or start with `claude --permission-mode plan`). Ctrl+G opens the plan in an editor.
- The owner can choose the **Learning** output style (`/config` → Output style → Learning). It adds short Insight notes and leaves `TODO(human)` pieces for the owner to write. Explanatory gives the notes without the exercises.
- The pictures are in `docs/spec/design/`. Reference them: "build this to match `docs/spec/design/FolderView.png`".
