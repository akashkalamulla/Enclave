# 10 · Decision log

Each entry records the choice, the alternatives considered and why. Don't change a decision without the owner's agreement. If one is revisited, add a new entry rather than editing the old one. When two entries disagree, the newer one counts.

## D1 · Backend framework: FastAPI

- **Context:** the API serves only the SPA, and its work is mostly waiting on the network:
  - streaming encrypted pieces to and from several clouds at once
  - long-lived connections (WebSocket device approval, live progress)
  - strict input validation
- **Decision:** **FastAPI** (ASGI, async end to end) with SQLAlchemy 2 async.

| Option | Verdict | Why |
| --- | --- | --- |
| **FastAPI** | Chosen | Async-first on Starlette; streaming and WebSockets built in; strict Pydantic validation; generated OpenAPI (which feeds the TS client); security checks as reusable dependencies; the largest async Python ecosystem |
| Litestar | Credible alternative | Async, msgspec serialization, CSRF and sessions built in; a smaller community and fewer examples. The design maps onto it almost one-to-one if needed later |
| Django + DRF | Rejected | Its admin, templates, forms and session auth would go unused (React SPA; the server sees only ciphertext). Django's own docs say transactions don't yet work in async mode, and for non-ORM I/O (upstream HTTP fan-out, SSE, long-lived requests) the extra sync thread per request caps concurrency. That is Enclave's core workload. Auth (passkeys, TOTP, number matching, lockouts) would be custom anyway. To be fair, Django 6.0 has async ORM, cache, auth and sessions APIs, and for a full-stack site with an admin it's still quicker |
| Django Ninja | Medium | FastAPI-style API but inherits Django's async limits |
| Flask | Rejected | Sync (WSGI); no built-in validation or API docs |

Raw speed doesn't decide this: for a personal vault the network to Google and MEGA is the bottleneck.

## D2 · Database: PostgreSQL (not MySQL as in 9Drive)

Real async transactions via asyncpg, row locks (needed for the audit chain head), JSONB, arrays and `ltree`/closure tables for the folder tree. Role separation keeps the audit table INSERT-only.

## D3 · Background jobs: Taskiq with Redis

Async-native workers in the same codebase and image as the API. arq would also work; Celery is sync-first and heavier. Redis also serves rate limits, lockouts and pub/sub.

## D4 · Zero-knowledge, browser-side encryption

9Drive's server sees plaintext. Enclave encrypts everything in the browser, so a stolen server or a curious cloud provider learns nothing about contents or names. The cost: no server-side search, previews or thumbnails, and the honest limit that a compromised server could serve malicious JS (`02-security-model.md` §12).

## D5 · Frontend: React + Vite single-page app (no SSR)

| Option | Verdict | Why |
| --- | --- | --- |
| **React + Vite SPA** | Chosen | The largest ecosystem for accessible components, passkeys and data fetching; static files behind Caddy; strict CSP is easy without hydration scripts; AI tools and tutorials know it best |
| Next.js | Rejected | Its server features (RSC, SSR) can't see plaintext, so they go unused; adds a Node server to run and attack; inline hydration scripts fight a strict CSP; static export keeps the complexity without the benefit |
| SvelteKit | Rejected | Smaller bundles but a smaller accessible-component ecosystem and less learning material |
| Vue + Vite | Rejected | Smaller security and passkey ecosystem; a second style to learn |

Current versions are **Vite 8** (Rolldown bundler, March 2026) and **React 19.3** (September 2026, adds Trusted Types support, which the CSP relies on).

## D6 · Routing: TanStack Router

In a pure SPA it type-checks every path, param and search param at compile time, so a link to a missing route fails the build. React Router v7's best type safety needs its framework (SSR) mode.

## D7 · Components and styling: React Aria Components + Tailwind CSS v4 tokens

React Aria gives the strictest accessibility patterns (keyboard, focus, screen readers) while letting us draw the custom glass style. Tailwind v4 compiles CSS at build time (no runtime style injection, so a strict CSP works), with design tokens as CSS variables.

## D8 · API client: generated from OpenAPI (@hey-api/openapi-ts + TanStack Query plugin)

No hand-written fetch code can drift from the server. CI fails if the committed client is stale.

## D9 · Browser crypto architecture

- One **dedicated Web Worker** holds every key, non-extractable where WebCrypto allows. The page talks to it only through `crypto/client.ts` (Comlink).
- **The vault key is an HKDF base.** Three working keys (file-wrapping, names, history) are derived from it, so each key has one purpose.
- **AES-256-GCM per 4 MiB chunk** with AAD = file id ‖ index ‖ **is-last**. The original backend plan bound only the file id and index; the is-last flag was added for truncation protection.
- **The service worker borrows one file key** only while that file plays.
- **Nothing persists.** A refresh means unlocking again.

## D10 · Passphrase KDF: Argon2id (256 MiB, 3 passes) via hash-wasm

WebCrypto has no Argon2. hash-wasm is maintained, while argon2-browser hasn't released since 2022. 256 MiB makes offline guessing expensive. Parameters are stored per vault so they can be tuned (timed on the owner's phone in feature 9).

## D11 · Redundancy: 2-of-3 erasure coding (zfec) or 2 full copies

- **3 pieces, any 2 rebuild:** 1.5× overhead, and survives one account loss. This is the vault default.
- **2 full copies on different providers:** 2× overhead, simpler and fast to read. Used for "Important video".
- **1 copy:** no protection, explicit opt-in only.
- **Segments are up to 1 GiB,** so each piece is about 512 MiB, small enough for free accounts.
- **Free accounts hold at most 1 piece per segment,** so losing every free account still loses nothing.

## D12 · Providers: Google Drive and MEGA only (v1), behind one adapter

- **Google Drive** with the `drive.file` scope (sees only files Enclave creates) and resumable uploads.
- **MEGA** via a session (password discarded) or S4 keys for Pro accounts.
- A local-disk fake adapter for development and tests.
- More providers can be added later without touching upload or download code.

## D13 · Cloud credentials: envelope encryption with the server key (not the vault key)

Integrity checks, moves, quota sync and purges must run **while the owner is signed out**, so the server must be able to use the credentials. Each credential gets its own AES-256-GCM data key, wrapped by a master key in a root-only secret file (or KMS). This replaces 9Drive's single env-var key and allows rotation. The UI copy "locked with your vault key" is wrong and must change.

## D14 · Sessions: HttpOnly cookies + CSRF, not bearer tokens

`HttpOnly` `Secure` `SameSite=Strict` cookies, with the token stored server-side only as a hash, 12 h absolute, 30 min idle, and rotated on sign-in and step-up. Bearer tokens in `localStorage` are readable by any XSS (9Drive's own production notes suggest moving to secure cookies).

## D15 · Factors: passkeys by default; password + TOTP together as fallback

- **Passkeys** are phishing-resistant and count as two factors (device + biometric or PIN).
- **The password is never enough alone.** TOTP is checked in the same request, and a correct password with a wrong code fires the tripwire.
- **TOTP uses SHA-1, 6 digits, 30 s**, because every authenticator app supports these. That includes Microsoft and Google Authenticator.
- **One set of 10 single-use recovery codes.**

## D16 · New-device approval: Enclave's own number matching via the PWA

Microsoft Authenticator's tap-to-approve only works for Microsoft accounts. Enclave pushes to its own installed web app, which shows 3 numbers and needs a passkey confirm. A deny or wrong number triggers a full lockdown.

## D17 · Audit: hash-chained, INSERT-only, weekly signed head

`hash = SHA-256(prev_hash ‖ canonical_json(event))`, written in the same transaction as the action. The DB role and a trigger block edits. A weekly Ed25519 signature of the head is emailed off-server, so even full server access can't quietly rewrite history. What the log holds, how long, and what the check finds: D37.

## D18 · Share links: the key in the URL fragment

`/s/{token}#key=…`. Browsers never send the fragment to any server, so not even the owner's server can open shared files. A password adds a second secret. A server-side verifier counts wrong tries (5 locks the link).

## D19 · Deletion: recycle bin + crypto-shredding

Thirty days in the bin by default (7, 30 or 90). Purge destroys the wrapped file key **first**, then the pieces, then the provider's trash, so leftover copies are unreadable. A mass-delete guard trips at 50 deletes in 10 minutes.

## D20 · Phone: installable web app (PWA), no native app

The same code handles approvals, push alerts, lock everywhere and browsing. iOS Web Push requires adding the app to the Home Screen (16.4+). This avoids App Store work for a personal tool.

## D21 · Repository: one monorepo (`api/` + `web/`)

Each feature is a vertical slice touching both halves. One AI session and one Compose stack see everything.

## D22 · Docker from feature 1

Dev and prod run the same services; secrets are files in both. Nothing is installed on the host. Mailpit catches emails in dev. Tests run in containers against an `enclave_test` DB (no testcontainers).

## D23 · Build order: 18 vertical-slice features in 4 gated phases, no dates

The owner learns each piece of logic as it's built. A phase ends when its gate test passes, not on a date. Hardening rules apply from the feature that introduces them.

## D24 · Single owner

No teams or roles. Recipients get one file through a link; scripts get scoped API keys.

## D25 · Visual design: 9Drive-style glassmorphism, dark first

A dark navy page with teal, indigo and sky glows and frosted glass panels (`blur(25px) saturate(140%)`). The type is Inter, Space Grotesk and JetBrains Mono, and the accent is teal `#5eead4`. Blur is used only on large surfaces, with a solid fallback.

## D26 · Main pool: one placement engine and two labels

- **Context:** some accounts are for a purpose, like the main and the office Drive, and must not fill up with random pieces. Others exist only to give space. The first version of this spec treated all accounts the same.
- **Decision (owner, 2026-12-28, "let's go with one engine"):** all accounts together are the **main pool**. Each one has a label: **storage pool** or **primary account**. A file is added in one of three ways: normal, leave one side out, or one chosen primary account. One function, `plan_places`, decides every place.

| Option | Verdict | Why |
| --- | --- | --- |
| **One engine, two labels** | Chosen | The safety rule is written once. Cost: changing a label means checking every file on that account |
| Two separate pools | Rejected | "The pool is full, use a primary account" needs extra code, and everything is built and tested twice |
| A list of accounts saved on each file | Rejected | It forgets why the file is there, so it goes wrong when an account changes or closes |

Full design: `docs/2026-12-28-main-pool-design.md`.

## D27 · The safety rule for free accounts

- **Context:** the owner uses free Google Drive and free MEGA accounts only. D11 allows at most 1 piece per segment on free accounts, so with only free accounts nothing could be saved.
- **Decision (owner, 2026-12-28):** every piece or copy of a segment goes to a **different account, and at most one of them to MEGA**. Losing any one account never loses a file. The only exception is a file whose backup the owner turned off, after the screen said what that means.
- **2 full copies** are one on Google and one on MEGA. One exception: "leave out the storage pool" may use two Google accounts, because the owner's primary accounts are both Google. The window says what that means.
- **1 copy** exists only on a chosen primary account with its backup turned off.
- **This replaces** the last line of D11, and its lines about 2 copies and 1 copy. The rest of D11 stays.
- **Accepted risk:** if Google closed all accounts together, files kept as 3 pieces would be lost, because at least 2 of the 3 pieces are on Google.

## D28 · The owner starts the repair

- **Context:** Enclave can't tell a closed account from one that only needs a new sign-in.
- **Decision (owner, 2026-12-28, "I start it"):** when an account stops answering, Enclave sends an alert, reminds the owner every day and moves nothing. Files still open from their other parts. The owner tests, reconnects, or says "This account is gone" and starts the repair with the passkey.
- **Rejected:** a repair that starts by itself. It could move many GB because of a short problem, and use accounts the owner wants to keep apart.
- **Accepted risk:** until the repair ends, one more closed account can lose files. The window and the daily reminder say so.
- A single damaged piece on an account that works is still made again by itself, on the same account.

## D29 · Piece layout: chunk by chunk

- **Context:** the first version of this spec split a whole segment of up to 1 GiB. Playing the middle of a video would mean rebuilding all of it, on a server with 2 GB of memory.
- **Decision (2026-12-28):** each encrypted 4 MiB chunk is cut into two halves of 2 MiB, and zfec works out a third part from them. Piece 1 is all the first halves, piece 2 all the second halves, piece 3 all the third parts. Any chunk can be read with one small range from two pieces.
- **Cost:** the layout can't be changed later without moving every file. So it has a number (`segment.layout = 1`), and fixed test examples come before the first real upload.
- Reads use Google first and MEGA only when it is needed, because MEGA limits downloads.

## D30 · The code folder, and a Python venv on the PC

- **Context:** until now the rule was that nothing is installed on the PC, not even for the editor. The folder `C:\Enclave` was only an example for the real Enclave.
- **Decision (2026-12-31, by the owner):** the code lives in `C:\Enclave`. A Python venv in `api/.venv` is allowed. It helps the editor (names, types, hints) and runs the small scripts of the skills in `.claude/skills/`.
- **What stays:** the app and all tests run only in Docker. If the venv and Docker disagree, Docker is right.
- **Cost:** after a change of the Python packages there is one more command: `uv sync --project api --frozen`.
- The real Enclave with the owner's files gets a folder of its own later, for example `C:\Enclave-Live`.

## D31 · First the whole backend, then the screens

- **Context:** until now every feature was built in one go, from the database to its page (D21, D23). After feature 1 the owner wants to finish the whole backend first, and to connect the screens to its API after that.
- **Decision (owner, 2026-12-31):** features 2 to 17 are built in two rounds, each in the order of `07-build-plan.md`. Round 1 is the backend of each feature: migration, routes and tests. Round 2 is its screens, connected to the finished routes. Feature 18 comes last.
- **So that both halves fit together:**
  - Before a feature is planned, its approved screens are compared with its routes. Every number, button, state and message needs a route or a field.
  - The list of all routes is a file in the repository, `api/openapi.json`. A test fails when it is old. In round 2 the page's client is made from it. The running server does not show this list, because it helps an attacker.
  - The server can't encrypt or decrypt. So a **test browser** plays the page: it signs in, makes keys, and encrypts names and chunks. It lives only in `api/tests/`, never in `api/src/`. Its fixed examples are saved as files, and the real page must pass the same ones in round 2.
  - The owner tries every feature with one command that uses this test browser.
- **Cost:** until round 2 there are no new pages to click. A real passkey, the phone and the player are tested only then. Gates 1 to 3 are passed twice: first without pages, then with them.
- **This replaces** the vertical slices in D21 and D23. One repository, the order and the gates stay.

## D32 · Own branch, then dev, then production, in a public repository

- **Decision (owner, 2026-12-31):** nothing gets into `production` before the owner tested it in `dev`. Every change goes this way:
  1. **Its own branch,** made from the newest `dev`: `backend/NN-name` in round 1, `frontend/NN-name` in round 2, `fix/NN-name` for a bug.
  2. **`dev`:** the branch is merged when its checks on GitHub are green. The owner tests there.
  3. **`production`:** after the owner's yes, it gets exactly the commit that the owner tested.
- `dev` is the default branch on GitHub. So the weekly check and the updates of other people's code work on it. Those updates go the same way.
- Plain `git merge --no-ff`, no pull requests: only one person works here. The branches stay, so everybody sees what belongs to which feature.
- Until Gate 4, `production` is only a branch with tested code. The real Enclave with the owner's files does not exist yet.
- **The repository stays public for now.** Everybody can read the code, the documents and every old version of them. So secrets, email addresses, names of other projects and details about the owner's PC stay out. Commits carry GitHub's private email address. Notes that must not be public are in `docs/private/`, which git ignores.
- **A red check says what failed (owner, 2027-01-02).** Without an account on GitHub, nobody can read the log of a check, but everybody can read its notes. So when a check is red, it writes there which tests failed: only the name of each one and its reason, with the line in our public code, and no secrets (`docker/failed_tests.py`). The checks may still only read the repository.

## D33 · Updates of other people's programs

- **Context:** Enclave uses more than 40 programs of other people. If their updates wait too long, holes stay open, and one day a big step disturbs the owner's daily work. If they come in by themselves, they can break Enclave or lose data.
- **Decision (owner, 2026-12-31):** small updates reach production regularly. Big ones never come in by themselves, but the owner hears about them and sees them in a log.
- **What is big:** a new first number (PostgreSQL 18 to 19). For Python also a new second number (3.14 to 3.15).
- **Small updates.** The robot (Dependabot) suggests them once a week, never younger than 3 days.
  - All open ones go together on one branch, `fix/updates-YYYY-MM-DD`, and then the way of D32: all checks, `dev`, the owner's test, the owner's yes, `production`.
  - **When:** before each new feature, and also when a reminder arrives in the log. When Enclave is live and no feature is being built, at least once a month.
  - The Playwright image in `web/Dockerfile` and `@playwright/test` change together.
  - A red one stays out, and the owner hears why.
- **Big updates** are planned like a feature, with their own branch and plan. Nobody merges one without the owner's yes, also when it is green. The checks start with an empty database, so they can't see that the data of PostgreSQL 18 does not move to 19 by itself.
- **The log** is the issues on GitHub with the label `big-update`, one open issue for each program. The job "big updates" (`.github/workflows/big-updates.yml`, `docker/big_updates.py`) fills it once a week, and by hand.
  - It covers Python, PostgreSQL, Redis, Node, and the direct packages in `api/pyproject.toml` and `web/package.json`. The robot hides big versions of exactly these. A big version of everything else comes as a suggestion of the robot: Caddy, Mailpit, `uv`, the Playwright image and the steps on GitHub.
  - It reminds the owner 90 and 30 days before the repairs for our version end, and when they have ended. This also counts when a small update is enough.
  - It turns red when a list does not answer. It never says "all fine" without an answer.
  - **An issue stays open until its update is in production.** Then the owner closes it. An issue that is closed too early comes again. Never write "closes #6" in a commit: GitHub would close the issue when the commit reaches `dev`.
- **Cost:** a new program in a Compose file or a Dockerfile must be added to the script and to the robot's filter, or it stays a suggestion of the robot.

## D34 · The skills are part of every feature

- **Context:** the skills in `.claude/skills/` hold the advice of well-known books. Until now they were only an offer, and nobody could see if they were used.
- **Decision (owner, 2026-12-31):** in every feature, load the skill with the Skill tool **before** the step that it belongs to, and follow it. This spec and the owner's decisions win when a skill says something else.

| Step | Skills |
| --- | --- |
| Plan | `software-design-philosophy`, `clean-architecture` |
| Plan has new terms and rules (accounts, folders, shares) | `domain-driven-design` |
| Plan has tables, jobs, uploads or moves | `data-intensive-systems` |
| Plan talks to another service (Google, MEGA, mail, Redis) | `production-readiness` |
| Plan has uploads, streaming or live messages | `web-network-performance` |
| Code | `clean-code` |
| Change of code that is hard to change | `refactoring-code-smells`; without tests: `legacy-code-change` |
| Before the push | `clean-code` again, as a review of the whole branch |
| Gates 1, 2, 3 and 4 | `software-quality-playbook`, over everything built so far |

- **If the account has the superpowers skills,** these are part of the rule too: `writing-plans`, `test-driven-development`, `executing-plans`, `systematic-debugging`, `verification-before-completion`.
- **So that the owner can see it:** every feature plan and every note in `docs/features/` has a part "Skills". It names each skill that was used, and one thing that it changed.

## D35 · Database roles at every start, and the table `owner` grows with its features

- **Context:** the spec made the two roles and the test database with an init script of PostgreSQL. Such a script runs only once, when the database is empty. If it breaks in the middle, it never runs again. A new password never arrives, and a restored backup has no roles. The spec also gave the table `owner` all its columns at once. Some of them belong to vault keys that still have open questions.
- **Decision (owner, 2026-12-31):**
  1. **The helper `db-roles`** (`docker/db-roles.sh`) makes the roles `enclave_app` and `enclave_migrate` at every start, and in the building copy also the database `enclave_test`. It takes the passwords from `secrets/db_app_url` and `secrets/db_migrate_url`. `docker/dev_secrets.py` makes both files, nobody writes them by hand.
  2. **The table `owner` starts with five columns:** `id`, `created_at`, `email`, `password_hash` and `must_change_password`. The columns for the authenticator code come with feature 3, those for the vault keys with feature 9. The full list in `04-backend.md` stays the goal.
- **So the start has an order:** PostgreSQL, then `db-roles`, then `migrate` (it runs `alembic upgrade head`), then the server. If one of them fails, the server does not start.
- **The rights stay strict.** Only `db-roles` and `migrate` get the key that changes tables. While building, `api` gets it too, because the tests need it. `docker/check_compose.py` checks this. Every migration that makes a table also says what `enclave_app` may do with its rows.
- **Cost:** every start takes a few seconds more. A new password for a role needs a stop first, because Docker on Windows holds on to a deleted file while a container uses it.
- **This replaces** the init script (`docker/postgres-init/`) in feature 2 of `07-build-plan.md` and in `08-dev-environment.md`.

## D36 · One mistake is not an alarm, the way back in, and the end of the setup

- **Context:** in D15, one mistyped code with the right password already fired the tripwire. Nobody had said how the owner gets back in, or when the first-time setup is over. And the approved sign-in picture had no field for the email, although the API expects it.
- **Decision (owner, 2026-12-31 and 2027-01-01):**
  1. **The tripwire fires after 3 wrong codes in a row** with the right password. Only a complete sign-in sets the count back to 0, time does not. Every wrong code leaves its trace in the database. The answer is always the same general "no", so nobody learns that the password was right.
  2. **The way back in:** after the tripwire all sessions end. The old password with a right code then opens only one thing: set a new password, which must be different. A recovery code works in place of the code from the app, also for a normal sign-in. It needs the password too, works once, and a wrong one counts like a wrong code. So `POST /auth/recovery-code` belongs to feature 3.
  3. **The first-time setup is finished when the first code from the app is confirmed.** Until then, `POST /setup` may start again: it replaces the unfinished owner and ends its session. After that it is closed for good. An unfinished owner can reach only the setup of the authenticator.
  4. **Signing in asks for email, password and code,** in one request. The sign-in screen gets a field for the email in round 2.
- **Smaller rules, also with the owner's yes:**
  - `GET /setup` is new. It says only if the setup is still open.
  - The owner password has 12 to 200 characters. Everything that somebody types has a longest length, so one very long text can't keep the server busy.
  - A used code with the right password counts like a wrong one: somebody may have watched the owner type it.
  - A wrong code during the setup does not count.
  - More wrong codes after the tripwire don't end the session in which the owner chooses the new password. Otherwise a thief could keep the owner out.
  - The saved new password ends this sign-in: the owner is in, and the count is 0.
  - The value for `X-CSRF-Token` is calculated from the session token for its own purpose, so it is never the same as `token_hash` in the database.
- **Until feature 7** there is no step-up. So a finished authenticator can't be replaced or removed, and the password can be changed only after the tripwire.
- **Accepted for a short time:** until feature 6, nothing stops a thief with the email and the password from guessing codes for hours. Feature 6 limits this for the whole account. How, and until when, is in [`handover.md`](../handover.md).
- **Cost:** a thief has two tries between two sign-ins of the owner without an alarm. Each one leaves a trace, and from feature 5 on also an alert.
- **This replaces** "a correct password with a wrong code fires the tripwire" in D15. The rest of D15 stays.

## D37 · The audit log stays forever, and what it can and can't show

- **Context:** D17 says how the chain works, but not how long entries stay, what the check finds, or what an entry may hold. A chain alone does not notice when the last entries are missing. And the screen shows file names, which the server must never know.
- **Decision (owner, 2027-01-01):**
  1. **Entries stay forever.** Nothing deletes or changes them, also not the server. The guard in the database refuses UPDATE, DELETE and TRUNCATE for every role.
  2. **The check finds** a changed entry, a missing one in the middle, and missing ones at the end. So the newest number and hash also stand in a place of their own, `audit_head`. The numbers have no gaps: a `bigserial` skips a number when a request is undone, so the next number is taken while the row of `audit_head` is locked.
  3. **The columns for IP, country and device** exist from the start and belong to the hash, but stay empty. Feature 6 fills IP and country, feature 8 the device.
  4. **No file names, folder names, email addresses, passwords, codes or tokens.** For a file there is only its id, and the browser finds the name. The page also makes groups like "Wrong password ×5": the log has one entry for each event.
- **Smaller rules, also with the owner's yes:**
  - One request writes one entry. The third wrong code is one entry `tripwire_fired` with the reason in it. So it takes as long as every other "no", and nobody can measure that the password was right. A sign-in with a recovery code is one entry `recovery_code_used`.
  - `actor` has a new word, `unknown`, for somebody who is not signed in. It may also be the owner with a typing mistake.
  - A sign-in before the setup is finished is refused too, and gets an entry.
  - Plain text in `details` is refused while the server runs, not only by the type check. A name that gets in by mistake could never be removed.
  - Undoing the migration is refused while the log has an entry.
  - Signing out writes one entry, also when two requests do it at the same moment.
- **Blocked requests** (feature 6): one entry for each address in a period of time, for every reason: a lockout, a ban, the country, Tor or a VPN. Otherwise every stranger could make a log longer that is never deleted. Every single try is a row in `login_attempt`, where old rows are deleted.
- **The known limits:**
  - **Who controls the whole database can rewrite the whole chain,** with a new `audit_head`. Only the signed weekly copy of feature 17 shows that.
  - Who breaks into the running server can add wrong entries, but can't change old ones.
  - Who changes an entry and also calculates its hash again is found at the next entry: the check names the number after it.
  - The check names only the first break. A broken log stays broken.
- **Accepted for a short time:** until feature 6, everybody who can reach the sign-in can make the log longer. Today that is only the owner's PC.
- **This adds to** D17, and replaces "every blocked request gets an audit event" in `02-security-model.md`.

## D38 · Alerts: saved with their entry, few emails, and advice that fits the moment

- **Context:** D17 and D37 say how every event gets into the log. Nobody had said what happens to its alert when a part is off, how many emails a row of wrong sign-ins makes, what an email says, or what a timed job does that was missed while the PC slept. And the spec put an alert into the queue only after the saving: when the server stops between the two, this alert is lost.
- **Decision (owner, 2027-01-01):**
  1. **No alert gets lost.** It is saved together with its entry in the log, and Redis only wakes the worker up. When Redis, the worker or the mail server is off, the alert waits in the database. It is tried again after 1, 2, 5, 10 and then every 15 minutes, until it is delivered. At worst it comes twice. The email says when it happened, not when it was sent.
  2. **Wrong sign-ins don't fill the mailbox.** The first one sends an email at once. The next ones are collected: at most one email every 15 minutes, with the number of tries. **Two kinds count apart, each with its own 15 minutes:** tries with a wrong password or email address, and tries where the password was right. So the first try with the right password never waits, also when a thief tried wrong ones before. An email that is on its way counts too, so fast tries still make only one. The tripwire never waits.
  3. **Always on, without a switch:** the tripwire, a used recovery code, a new owner password, a new authenticator. The others have a switch and start as in `design/Security.png`. Signing out sends nothing. What counts is how the switches stood when the entry was written.
  4. **An email says in plain words** what happened, when (in the owner's time zone), and what to do if it was not the owner. It never holds a password, a code, an email address or a file name. **It never holds a link,** so the owner knows that an email with a link is a fake.
  5. **It says when the password was right** and only the code was wrong. The answer on the page stays the same general "no" (D36).
  6. **The advice fits the moment when the email is sent,** not only its entry. After the tripwire, who signs in first chooses the new password: then the email says "sign in now, and choose a new password yourself". When the password was changed after the event, it says that, and that there is nothing to do if that was the owner. Otherwise it explains how to sign everybody out at once.
  7. **A timed job that was missed runs once** when the PC is back, not once for every missed time. A job that was stopped in the middle starts again by itself, and it does no harm when a job runs twice. The last run stands in the database, and the database decides who starts a job. So two clocks at the same moment never start it twice.
  8. **A timed job has a longest time.** After it, the job is stopped and counts as failed. A job that fails twice in a row makes one alert, and the next one only after it has worked again.
- **Smaller rules, also with the owner's yes:**
  - The table `alert` holds only the number of the entry, without a key to `audit_event`. Nothing deletes an entry, so a key would protect nothing. But it would change how the log refuses `TRUNCATE`.
  - No email before the setup is finished, because until then everybody can type an address into `POST /setup`. The first email comes right after it, and counts as the test message of the channel.
  - **The setup refuses an email address that no email can go out to,** like `anna@example,com`, or one with a sign that nobody sees. The setup and the sending ask the same function, so they always agree. The sign-in does not ask it: nobody who already has such an address is locked out.
  - Two more alerts have no switch: a job that failed twice, and the test alert. A test alert leaves an entry and goes the same way as a real one. At most one a minute and 10 in 24 hours.
  - A switch gets its row together with the feature that uses it. A switch that does nothing would be a false promise.
  - The bell and the side menu show the same number: the alerts that the owner has not seen. It is 0 again when Activity is opened, for all devices.
  - "Alerted" in the log means that the alert was delivered. The entry itself can't be changed, so this stands in `alert_delivery`.
  - The live line only sends: the kind and the number of an entry, and what a page must do at once (lock, sign out). It is only for who is fully signed in, and it checks `Origin` exactly, with the port. An open line is no click. Neither is a request with the header `X-No-Click`, which the page sends with everything that it loads by itself.
  - Only the worker gets `smtp_url`, and it gets no `server_master_key`. Redis has a password. Results of jobs are not saved there: Taskiq would read them as pickle, and then who can write into Redis could run code in Enclave.
  - A time in the database that lies in the future, because the clock was wrong, holds back no alert and no job.
  - When the worker dies, Docker starts it again (`restart: on-failure`). Otherwise no alert could tell the owner that it is dead.
- **The known limits:**
  - "Delivered" means that the mail server took the email, not that it arrived.
  - The advice is right when the email leaves. Who reads it hours later may find it old. Then the newest email counts.
  - Who can read the owner's mailbox learns from an email that a password was right. So the mailbox needs a second step of its own when signing in.
  - Until feature 7, an email address that is written right but is the wrong one can't be changed, like `ana` instead of `anna`.
- **This replaces** "after commit, it enqueues `deliver_alert`" in `04-backend.md` §7, and "high priority alerts are retried until delivered" in `02-security-model.md` §9: now every alert is.

## D39 · Lockouts: who is counted, what strangers may leave behind, and a limit for the whole account

- **Context:** the spec had one line about lockouts: 5 tries, then 15 minutes, 1 hour, 24 hours. It did not say whose address counts behind Docker and Tailscale, when a count is 0 again, what happens when somebody uses very many addresses, or who stops a thief who has the right password. D37 promised one entry for each blocked address "in a period of time", without saying how long that is. And today the country and Tor checks would only lock the owner's own devices out.
- **Decision (owner, 2027-01-01 and 2027-01-02):**
  1. **5 tries for each address, then a lock of 15 minutes, 1 hour, 24 hours.** A try is counted **before** the slow calculation, and a complete sign-in takes it back. Otherwise 50 tries at the same moment all get through, because none of them is counted yet. The count is 0 again after a complete sign-in from this address, or after 24 hours without a wrong try. A lock is only for signing in: who is signed in goes on working, and can sign out.
  2. **The page hears two numbers:** how many tries are left, and how long the lock lasts. They depend only on the address, never on what was wrong, also when the tripwire fires. A lock answers `423` with the time.
  3. **A limit for the whole account.** After 10 wrong codes with the right password in 24 hours, from all addresses together, codes from the app are refused, also the right ones, until the first of the ten is 24 hours old. So a thief has a chance of about 1 in 33,000 a day. A recovery code still works, and a new password sets the count back to 0. The page gives only the general "no". The alert says all of it, has no switch and never waits.
  4. **What a stranger leaves in the log has an end.** Each new lock makes one entry. While an address is blocked, for whatever reason, its requests make at most one more in 24 hours. At most **20 addresses in 24 hours** get entries of their own. From the next one on there is **one joint entry**: at once, and then at most one an hour, with the number of addresses and of tries. This holds for wrong tries too, not only for blocked ones. `login_attempt` counts every request.
  5. **This is the one exception to rule 4 of `00-README.md`:** tries from addresses without a place in the log are counted in the same transaction, and the log gets one joint entry for them. Everything else keeps its entry in the same transaction.
  6. **No flood hides a try with the right password.** It keeps its own entry, and its email follows D38, until the limit of point 3 is reached. Emails about locks are collected like wrong sign-ins, with 15 minutes of their own: the first one at once, then at most one every 15 minutes.
  7. **An email about a try with the right password while codes from the app are refused** says exactly that: the password was right, until when codes are refused, and that a recovery code works. It can be the owner with a right code.
  8. **An email says from which address it came, with brackets:** `203[.]0[.]113[.]7`. So no mail program makes a link out of it.
  9. **All these counts stand in PostgreSQL, not in Redis.** Signing in works without Redis (D38). With the counts in Redis there would be no limit while it is off, or nobody could get in.
  10. **The country and Tor checks come later,** together with a switch "private or public". They must be there before anybody else can reach Enclave, and before the first share link goes to another person (`07-build-plan.md`). Until then there is no MaxMind account and no job `refresh_blocklists`, the column `country` stays empty, and no page says "Only Sri Lanka allowed" or "Tor exits blocked". A switch that does nothing would be a false promise.
  11. **The server's role still may not delete anything.** A function in the database, `delete_old_rows()`, deletes only what is old enough: `login_attempt` after 90 days, sessions 90 days after their `expires_at`, and the counts of an address after 2 days. It never looks at `revoked_at`, because the server may change that one: a taken-over server could set it back and delete the sessions of today. One call takes at most 10,000 rows of each kind. So the nightly job calls it again, each call saved by itself, until nothing old is left. Otherwise a flood could fill the tables faster than one call a night.
  12. **The owner's midnight is always a border between two rows of `login_attempt`.** Otherwise the chart per day (feature 17) could never separate 23:50 and 00:10 again. So one row counts a quarter of an hour: every time zone of today differs from world time by whole quarters.
  13. `PUT /security` and the ban list need a fresh passkey check, so they wait for feature 7.
- **Who is asking:**
  - Only Caddy may tell the server the address of a visitor, and Vite while building. Caddy believes only what stands directly in front of it: the PC itself and Docker's gateway, where Tailscale Serve comes in. The server reads `X-Forwarded-For` from the right side, and the first address that is not ours is the visitor. So each device counts by itself, and nobody can make up an address.
  - An IPv4 address counts by itself. From IPv6 the whole network (`/64`) counts as one, because one visitor owns all of it. Only in the network of Tailscale (`fd7a:115c:a1e0::/48`) each address counts by itself.
  - `127.0.0.1` means the PC where Enclave runs.
- **Smaller rules, also with the owner's yes:**
  - The fifth wrong try itself hears "locked", not "0 tries left". After a lock of 24 hours it begins again at 15 minutes, so one address has about 15 tries a day. A request while the address is locked makes no lock longer.
  - A start of the setup counts like a wrong try, and the finished setup sets the count back. `503 busy` and `422` never cost a try.
  - A wrong recovery code and a used code count toward the ten too, as they do for the tripwire.
  - While codes from the app are refused, they are not looked at, so a right one is not used up. A refused code still counts for the address and for the tripwire. So the brake of D38 works then too. But it does not make the time longer.
  - The sign-in that only opens "choose a new password" counts as a complete one.
  - One try makes one entry, also when several things happen at once. The first of these counts: tripwire, limit for the account, lock, wrong try. The others stand in its details.
  - A locked address that tries again makes an email too, collected with the locks.
  - An address keeps its place in the log until its last own entry is 24 hours old. A try with the right password needs no place.
  - The longest request is 64 KB, for every route, also when it does not say its size. The chunks of an upload get a larger limit of their own in feature 12.
  - One request has one place in the line of the passwords, for all its calculations and until it is decided. At most 4 tries are counted at the same moment, and they are decided one after the other. All others wait in the memory of the server, without a connection to the database. So a flood leaves connections for who is signed in, wherever it comes from.
- **The known limits:**
  - A program on the PC itself can name any address. It gets around the limit for one address, but never around the limit for the whole account.
  - Devices behind the same IPv4 address count as one, for example in a mobile network. A device in Tailscale has two addresses, so it has twice five tries.
  - A thief with the right password can keep the codes from the app refused, by trying again each time. A recovery code and a new password end that.
  - Very many addresses can still fill the line of the passwords. Then the owner hears `503 busy` for a while too.
  - After a wrong try, somebody else behind the same address can see that it happened (`GET /auth/tries`), but nothing more.
- **This replaces** "Redis also serves lockouts" in D3, "feature 6 fills IP and country" in D37 (now only the IP), the 403 for every block and the 8 MiB for a request in the older files, and the two parts "Accepted for a short time: until feature 6" in D36 and D37. It gives the "period of time" in D37 a length: 24 hours.
