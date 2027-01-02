# 07 · Build plan: 18 features, 4 gated phases

Build Enclave **one feature at a time**, in two rounds (D31):

1. **The backend** of features 2 to 17: their lines "Backend", "Tests first" and "Decide first". There are no new pages yet, so "done" is written for this round in [`docs/plans/backend.md`](../plans/backend.md).
2. **The screens** of the same features: their lines "Frontend", connected to the finished routes. Now "Done when" counts as it is written here.

Feature 18 comes after both rounds. Gates 1 to 3 are passed in each round: first without pages, then with them.

Finish a feature, watch it work in Docker, write its note in `docs/features/NN-name.md`, then bring it to `dev` and, after the owner's test, to `production` (D32). Then start the next.

The core rules (zero-knowledge, strict sign-in, audit log, hardening) apply **from the feature that introduces them onward**, so nothing gets bolted on at the end. There are **no dates**: a phase is done when its **gate** passes. If a feature grows past a few working sessions, split it (feature 11 splits naturally into fake adapter → Google Drive → MEGA, and feature 13 into its steps a, b and c).

Which screens belong to which feature: the canvas map in `06-ui-screens.md`.

```mermaid
flowchart LR
  P1["Phase 1 · Foundation<br/>features 1–8"] --> G1{{"Gate 1<br/>every sign-in, lockout and<br/>audit-chain test passes"}}
  G1 --> P2["Phase 2 · Vault and storage<br/>features 9–14"] --> G2{{"Gate 2<br/>a file still opens with any one<br/>account switched off, except a file<br/>whose backup you turned off"}}
  G2 --> P3["Phase 3 · Everyday features<br/>features 15–16"] --> G3{{"Gate 3<br/>a shared link opens in a fresh browser,<br/>and a restore from the bin works"}}
  G3 --> P4["Phase 4 · Hardening<br/>features 17–18"] --> G4{{"Gate 4<br/>full test restore passes,<br/>then real files go in"}}
```

The order follows dependencies: storage needs sign-in and keys first, and sharing needs storage.

---

## Phase 1 · Foundation

### Feature 1 · Docker stack and hello API

- **Backend:** monorepo skeleton (`api/`, `web/`, compose files, `secrets/`, `CLAUDE.md`); FastAPI app factory; `GET /api/v1/healthz`; Dockerfile with `dev` and `prod` targets.
- **Frontend:** Vite + React + TypeScript + Tailwind; `tokens.css`; the glass app shell and sidebar from the canvas (static); a status badge calling `/healthz`.
- **Infra:** Compose services `api`, `web`, `postgres`, `redis`, `mailpit`; Vite proxy for `/api` and WebSocket.
- **Logic to learn:** images versus containers, Compose networks and volumes, the Vite proxy, auto-reload.
- **Done when:** `docker compose up` starts everything and the page shows the API is up.

### Feature 2 · Database and migrations

- **Backend:** async SQLAlchemy engine and session dependency; Alembic; `pydantic-settings` reading secret files; the **`owner`** table with its first five columns (the others come with the feature that uses them); separate `enclave_app` and `enclave_migrate` roles and the `enclave_test` DB, made by the helper `db-roles` at every start (D35); the helper `migrate` runs the migrations before the server starts.
- **Frontend:** `npm run gen:api` wired to `openapi.json`; MSW and the first component test.
- **Logic to learn:** async sessions and transactions; how a migration is generated and applied.
- **Done when:** `docker compose up` creates the table (its helper runs `alembic upgrade head`) and the first test passes in the container.

### Feature 3 · Password and authenticator-code sign-in

- **Backend:**
  - `GET /setup`, `POST /setup` (owner email + password), open until the first code is confirmed (D36)
  - Argon2id hashing; TOTP setup (`POST /security/totp`, `/confirm`) with 10 recovery codes
  - `POST /auth/password` (email, password and code), checked together
  - `POST /auth/recovery-code` (email, password and a recovery code)
  - Sessions (cookie, hash in DB, idle and absolute expiry), CSRF
  - `GET /sessions`, `POST /auth/logout`
  - Tripwire (correct password + 3 wrong codes in a row → all sessions end, a new password is needed; the live message and the alert come with feature 5), and `PUT /security/password` for the way back in
  - A small `login_attempt`: every try with its reason. The IP address comes with feature 6
- **Frontend:** sign-in step 1 (PasswordField + CodeField); the authenticator setup dialog with QR, recovery codes shown once; a minimal Security page shell; 401 handling.
- **Logic to learn:** why Argon2id is slow on purpose; how a 6-digit code comes from a shared secret and the clock (TOTP); cookie flags; CSRF.
- **Tests first:** TOTP window ±1, code reuse refused, password-only refused, 3 wrong codes → tripwire.
- **Done when:** you sign in with a Microsoft Authenticator code, and a wrong code is refused.

### Feature 4 · Audit log

- **Backend:** `audit_event` with hash chain, `audit_head` with the newest number and hash; `record_event()` in the same transaction, always last; INSERT-only role + trigger; `GET /audit`, `POST /audit/verify`. The entries of feature 3 (D37).
- **Frontend:** Activity screen: audit table with filters kept in the URL; "chain verified" card with **Verify again**.
- **Logic to learn:** hash chains: why changing one event breaks every hash after it.
- **Done when:** editing one row by hand in `psql` (as the migrate role) makes verify point at that row.

### Feature 5 · Worker and email alerts

- **Backend:** `worker` container (Taskiq + Redis, which gets a password) with a clock for timed jobs; `deliver_alerts` with email via `aiosmtplib` → Mailpit; `alert`, `alert_channel`, `alert_rule`, `alert_delivery`, `timed_job`; `GET /alerts/unseen|channels|rules`, `PUT /alerts/seen`, `POST /alerts/test`; WebSocket `/api/v1/ws` with Redis pub/sub (D38).
- **Frontend:** `live/` WebSocket client; toasts; the alerts bell; alert settings section (email channel, rules, Send test alert).
- **Logic to learn:** job queues and retries; why slow work leaves the request.
- **Done when:** a failed sign-in puts an alert email in Mailpit and a live toast in the browser.

### Feature 6 · Lockouts

- **Backend (D39):** the address of a visitor, also behind Caddy and Tailscale; every try is counted in PostgreSQL before its calculation, with locks of 15 min → 1 h → 24 h (`ip_lockout`); the limit for the whole account (10 wrong codes with the right password in 24 hours); what strangers leave in the log (20 addresses, then one joint entry: `logged_ip`, `joint_entry`); `login_attempt` counts in quarters of an hour; `ip` in the log, in the sessions and in the search of `GET /audit`; emails about locks; the longest size of a request (413); the jobs `write_joint_entry` and `delete_old_rows`; `GET /auth/tries`, `GET /security`.
- **Not here:** the country and Tor checks ("Before anybody else can reach Enclave", below), `PUT /security` and the ban list (feature 7).
- **Frontend:** wait messages for 423 and 429 (time left, never which check); tries left on the sign-in page, also before the first one; Security "Strict login rules" (lockout steps, session length, idle lock), without the countries and Tor; signed-in devices list.
- **Logic to learn:** why a try is counted before the calculation; why the error never says which part failed.
- **Done when:** five wrong passwords lock sign-in for that IP and send an alert.

### Feature 7 · Passkeys and step-up

- **Backend:** `webauthn_credential`; `POST /auth/passkey/options|verify`; `POST /security/passkeys` (add, remove); `POST /auth/step-up`; `require_step_up` dependency on risky routes; what had to wait for step-up: a new or removed authenticator, `POST /security/backup-codes`, and a normal change of the password (D36); `PUT /alerts/rules` and `PUT /alerts/channels` (D38); `PUT /security`, `ip_ban` and the ban routes, with the switches of the strict login rules (D39); "Passkey or security key required" and "Always ask for a code" settings.
- **Frontend:** passkey sign-in (with autofill), add/remove passkey in Security, the step-up dialog plus an automatic retry wrapper for `403 step_up_required`.
- **Logic to learn:** the WebAuthn challenge and response; why a passkey is bound to the site and can't be phished.
- **Done when:** you sign in with a passkey, and changing a security setting asks for a fresh tap.

### Feature 8 · New-device approval

- **Backend:** `device` (token hash, trusted until), `device_approval`; `POST /auth/device/request`; `GET /devices/approvals/{id}`; `POST /devices/{id}/approve|deny`; Web Push via `pywebpush` (VAPID keys in `secrets/`); lockdown on deny, wrong number or expiry; a recovery code in place of the phone approval.
- **Frontend:** sign-in step 2 (big number, countdown, WebSocket wait); web app manifest + first service worker (push only); `/approve/$requestId` phone screen (3 numbers, deny); phone layout with bottom tabs.
- **Logic to learn:** push subscriptions and VAPID keys; WebSockets; number matching.
- **Note:** the phone must reach the dev stack over HTTPS here (Web Push and installation need it). Use a tunnel such as Tailscale or Cloudflare Tunnel.
- **Done when:** a second browser waits until you pick the matching number on your phone; a wrong number locks everything.

**→ Gate 1:** every sign-in, lockout and audit-chain test passes.

---

## Phase 2 · Vault and storage

### Feature 9 · Vault keys

- **Backend:** vault columns on `owner`; `GET|PUT /vault`; `POST /vault/recovery`; recovery-kit events.
- **Frontend:** the crypto worker (hash-wasm Argon2id, HKDF, AES-GCM, AES-KW via Comlink); `/unlock` with progress; **first-time setup** screens (passphrase, recovery kit print, download and verify); idle lock and cross-tab lock (`BroadcastChannel`); `vault.lock_everywhere` handling.
- **Logic to learn:** the key hierarchy (passphrase → KEK → vault key → working keys → file keys); what "wrapping" a key means.
- **Tests first:** known-answer vectors for KDF, wrap and unwrap; Argon2id RFC 9106 vectors.
- **Done when:** the database holds only wrapped keys, the recovery key unlocks the vault, and locking one tab locks all.

### Feature 10 · Folders

- **Backend:** `folder` (+ closure table or `ltree`); `GET /folders/{id}/children`, `GET /folders/tree`, `POST /folders`, `PATCH /folders/{id}` (409 on a move into a descendant), `DELETE /folders/{id}`; "Passkey to open" via `require_folder_passkey`; "Hide from Recent" flag.
- **Frontend:** Files and FolderView with names decrypted in the worker; breadcrumbs; the NewFolder dialog; virtual list; client-side search index (Ctrl K).
- **Logic to learn:** storing a tree in SQL; recursive queries; stopping a folder moving inside itself.
- **Done when:** "Important video" holds nested folders, and moving a folder into its own child is refused.

### Feature 11 · Storage accounts

- **Backend:** `StorageAdapter` protocol; **local fake adapter first**, then Google Drive (owner's OAuth client config, `drive.file`, PKCE, refresh token envelope-encrypted, quota detection, 1 KB test piece), then MEGA (`async-mega-py`; session only). S4 (`aioboto3`) is not needed now, because there is no Pro account; it can be added behind the same protocol. `storage_account` with its label (`role`: storage pool or primary); `GET /accounts`, `PATCH`, `PUT /accounts/order`, `POST /accounts/{id}/check|reconnect`; `sync_quotas` and `refresh_credentials` jobs.
- **Frontend:** the Main pool page with its two groups, storage pool and primary accounts (meters, health, drag priority inside a group, manage panel); adding a Google account (popup flow) and a MEGA account, each with its label; the first-run page. Changing a label comes in feature 13.
- **Boards:** `MainPool`, `AddAccount`, `AddMega`, `FirstRun`, `PhoneMainPool`, "Reconnect" in `AccountWindows`.
- **Logic to learn:** the adapter pattern; the OAuth authorization-code flow with PKCE; envelope encryption at rest.
- **Decide first:** Google's 7-day sign-in (Q26). Without an answer, every Google account needs a new sign-in once a week.
- **Done when:** a Google and a MEGA account, added from the Main pool page, show their space, health and label.

### Feature 12 · Encrypted uploads and downloads

- **Backend:** `upload_session`, `segment`, `piece`; `POST /uploads`, `GET /uploads`, `GET /uploads/{id}`, `PUT /uploads/{id}/chunks/{n}` (hash check, idempotent), `POST /uploads/{id}/complete`; capped spool; the **piece layout** (`segment.layout = 1`) and the room that an upload reserves; `distribute_segment` (**one full copy on one storage pool account first**, so test files only); `GET /files/{id}/manifest`, `GET /files/{id}/segments/{n}` with Range; `clean_uploads` job.
- **Frontend:** the Add files window, still without "Where to save" (it comes in feature 13, because a control that does nothing is worse than none); upload pipeline (slice → worker → PUT with backpressure), the **upload panel**, resume flow, streamed downloads through the service worker.
- **Boards:** `Main`, `UploadPanel`, `FirstFiles`.
- **Logic to learn:** AES-GCM nonces and tags; resumable uploads; streaming without holding whole files in memory.
- **Tests first:** chunk format vectors; fixed examples for the piece layout; two uploads that want the same last room; resume after an interrupted upload.
- **Done when:** a 2 GB video survives a refresh mid-upload and downloads with the same SHA-256.

### Feature 13 · Placement and folder rules

The rules are in `docs/2026-12-28-main-pool-design.md`, sections 5 to 7. The feature is built in **three steps**, and each one works at the end.

- **a) The engine and the three ways**
  - **Backend:** `plan_places`; `storage_rule`, `storage_policy`; 2 copies first, then **2-of-3 zfec**; `POST /storage/preview`, `GET /storage/policy`; `POST /uploads` with a choice; the download path reads any 2 pieces, Google first, and skips download-limited accounts.
  - **Frontend:** "Where to save" in the Add files window: normal, leave one side out, choose a primary account, with the place, the space and the safety; "Needs your choice" in the upload panel.
  - **Boards:** `Main`, `AddLeaveOut`, `AddChoose`, `PhoneAddFiles`.
- **b) Changing a file or a folder, and moves**
  - **Backend:** `PUT /folders/{id}/rule`, `PUT /files/{id}/rule`, `PUT /storage/policy`; the passkey for a move to a folder with another rule; `move_job`, `move_task` and `move_to_rule` (write → verify → switch → erase old); `GET /moves`, pause and resume.
  - **Frontend:** "Change where it lives"; the rule picker in FolderView and NewFolder; "Where it lives" chips; the move banner with progress and Pause; "How normal files are kept" on the Main pool page.
  - **Boards:** `ChangePlace`, `FolderView`, `NewFolder`, "Move" in `FileWindows`, "How normal files are kept" in `AccountWindows`.
- **c) Changing a label and removing an account**
  - **Backend:** a new `role` in `PATCH /accounts/{id}`, `DELETE /accounts/{id}`, `POST /accounts/{id}/preview`; the guard that keeps the storage pool big enough.
  - **Boards:** the first three windows and "Remove a primary account" in `AccountChanges`; "Remove" and "Account is full" in `AccountWindows`.
- **Logic to learn:** how any 2 of 3 pieces rebuild a chunk; why a move verifies before it deletes. `plan_places` is a good piece to write yourself: it is small, needs no network, and the tests tell you when it is right.
- **Tests first:** tests 1 to 12, 17 and 18 in section 12 of the design.
- **Done when:** a file still opens with **any one account switched off** (fake adapter outage, then a real account paused), except a file whose backup you turned off, and no part of a file ever lands on a side you left out.

### Feature 14 · Streaming playback

- **Backend:** efficient Range handling on `/files/{id}/segments/{n}`: only the asked chunks, with one small range from two pieces.
- **Frontend:** service worker `/stream/{fileId}` (range → chunks → fetch → decrypt → 206); lent file key over a `MessagePort`; **preview and player** screen; image and PDF previews via `blob:`.
- **Boards:** `Preview`, `PreviewPdf`, `PreviewPhoto`, `PreviewNone`, `PreviewDamaged`, `PhonePlay`.
- **Logic to learn:** HTTP Range requests and 206 responses; service workers.
- **Done when:** you can skip to the middle of a large video without downloading all of it.

**→ Gate 2:** a file still opens with any one account switched off, except a file whose backup you turned off.

---

## Phase 3 · Everyday features

### Feature 15 · Recent, Starred and Recycle bin

- **Backend:** `recent_event` (`GET|POST|DELETE /recent`); stars on files and folders (`GET /starred`); `deleted_at`, `GET /bin`, restore, restore all, `DELETE /bin/{id}` and `DELETE /bin` (step-up); `bin_settings`; mass-delete guard (Redis, 50 in 10 min); `purge_bin` (crypto-shred: key first, then pieces, then provider trash); erased summary.
- **Frontend:** Recent (decrypt history in the worker; Keep history; filters), Starred, Recycle bin (settings, step-up on delete forever, guard warning).
- **Logic to learn:** soft delete versus crypto-shredding.
- **Done when:** a restore works, and a burst of deletes past the guard pauses and sends an alert.

### Feature 16 · Shared links

- **Backend:** `share_link`, `share_access`, `share_defaults`; `POST/GET/PATCH/DELETE /shares`, revoke all, access log; recipient routes `GET /s/{token}`, `POST /s/{token}/email-code`, `POST /s/{token}/unlock` (lock after 5), `GET /s/{token}/segments/{n}` (expiry, limit, view-only); `close_shares` job; alert on open.
- **Must be there before the first link goes to another person:** everything under "Before anybody else can reach Enclave" (D39).
- **Frontend:** Share dialog (Strict links defaults), SharedLinks page, **recipient page** (boards `Recipient…`; read `#key`, then `replaceState`; password and email steps).
- **Logic to learn:** why the server never receives the `#` part; how a password verifier works.
- **Done when:** a link opens in a private window, and the server logs never show its key.

**→ Gate 3:** a shared link opens in a fresh browser, and a restore from the bin works.

---

## Phase 4 · Hardening

### Feature 17 · Remaining jobs and alert channels

- **Backend:** `integrity_check` with the small repair; `GET /integrity`, `POST /integrity/run`; accounts that stop answering (alert, then a reminder every day) and the **repair that the owner starts** (`POST /accounts/{id}/gone`); the MEGA reminder every 2 months; Telegram and webhook channels; `sign_audit` (weekly Ed25519) + `GET /audit/export`; `daily_digest`; `GET /activity/summary`, `GET /alerts/delivery`; API keys (if kept in v1; Q6).
- **Frontend:** Telegram and webhook setup; integrity card on the Main pool page; the windows for an account that is not answering and for the repair; Activity charts, top sources, delivery card; Export signed log.
- **Boards:** the other windows in `AccountChanges` and `AccountWindows`.
- **Solve first:** the weekly check downloads every piece, and that can use up MEGA's download limit (section 16 of the design).
- **Logic to learn:** scheduled jobs; repairing from the other pieces; digital signatures.
- **Tests first:** tests 13 to 16 and 20 in section 12 of the design.
- **Done when:** a piece you corrupt by hand is repaired on the next check. And after you switch a test account off for good and start the repair, any one other account can be off and every file still opens.

### Feature 18 · Production stack

- **Infra:** `compose.prod.yaml`; Caddy (automatic HTTPS, HSTS, strict CSP + Trusted Types, COOP/CORP, Permissions-Policy, SPA fallback, cache headers); non-root read-only containers with all capabilities dropped; secrets mounted read-only; nightly `pg_dump` encrypted with `age`, copied off-site; monitoring.
- **Must be there before the internet can reach it:** everything under "Before anybody else can reach Enclave" (D39).
- **Frontend:** production build served by Caddy; Playwright run against the production build with the strict CSP.
- **Logic to learn:** container hardening; backup and restore; threat-model review.
- **Done when:** a fresh server restored from backup opens your files.

**→ Gate 4:** the test restore passes. Only then do real files go in.

---

## Before anybody else can reach Enclave (D39)

Today only the owner's own devices reach Enclave. Before that changes, **and before the first share link goes to another person,** this must be built. It is planned like a feature, with its own branch and plan.

- **The country and Tor checks,** with one switch "private or public": a country allowlist with MaxMind GeoLite2 (the owner needs a free MaxMind account for it), the list of Tor exits, the daily job `refresh_blocklists`, and the column `country`. In the private mode they would only lock the owner's own devices out. Only when they exist may a page say "Only Sri Lanka allowed" or "Tor exits blocked".
- **An answer to two open points** in [`handover.md`](../handover.md): strangers can fill the line of the passwords, and nobody cuts off a slow sender.

---

## Definition of done (every feature)

"Screens" marks what is new in round 2.

- [ ] Tests written first for anything touching sign-in, crypto, placement or the audit log, and all tests pass (`pytest`, `npm test`; screens: the feature's Playwright path)
- [ ] `ruff`, `mypy --strict`, ESLint and `tsc --noEmit` clean
- [ ] The owner can try it against the Docker stack: with `api/tests/try_it.py`, Mailpit and `psql`; screens: in the browser, and on the phone where relevant
- [ ] The zero-knowledge test still passes (from feature 12 on): a marker name and marker contents never show up in a request, the database, a log, the spool or an account; screens: the same from the real page
- [ ] Every new security-relevant action writes an audit event (and an alert if a rule matches)
- [ ] No secrets, names or tokens in logs
- [ ] `api/openapi.json` is up to date; screens: the generated API client is regenerated and committed
- [ ] `docs/features/NN-name.md` written

## `docs/features/NN-name.md` template

```markdown
# NN · Feature name

## What it does (one paragraph, user's view)

## How it works
- The logic in plain words (the "why", not just the "what")
- Data: tables and columns added or changed
- API: routes added, with auth (session / step-up / public)
- Frontend: screens, hooks, worker functions

## Security notes
- What could go wrong and what stops it
- Audit events and alerts this feature emits

## How to test it by hand
1. …

## Tests added
- unit: …
- integration / e2e: …

## Skills
- Each skill that was used (D34), and one thing that it changed

## Open questions or follow-ups
```
