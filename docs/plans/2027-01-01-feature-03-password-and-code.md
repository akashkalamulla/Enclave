# Feature 3 · Password and code: the plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax.

**Status:** approved by the owner on 2027-01-01, with all six calls of section 8 and three additions: how the limit for the whole account works (task 1, for feature 6), a longest length for everything that somebody types (tasks 6 to 9), and a value for `X-CSRF-Token` that is never the same as `token_hash` (task 6).
**Branch:** `backend/03-password-and-code`, from `dev`

**Goal:** The owner sets up Enclave once, and then signs in with the password and a code from a real authenticator app. Three wrong codes with the right password end everything and force a new password.

**Architecture:** The rules are small parts that know nothing about the web: is this code right, does this password fit, how is a secret locked. The routes put them together. Everything that two requests could fight about is decided by one `UPDATE` in the database.

**Tech Stack:** argon2-cffi 25.1.0, pyotp 2.12.5, cryptography 51.0.1. Only for the tests: segno 1.6.6 (draws the QR code in the terminal)

**Spec:** D36 (made in task 1), `docs/spec/02-security-model.md` §6 and §7, `04-backend.md` §2, §3.1, §3.7 and §8, `07-build-plan.md` (feature 3), the rules in `docs/plans/backend.md`

## 1. What the owner decided

| When | Decision |
| --- | --- |
| 2026-12-31 | The tripwire fires after **3 wrong codes in a row** with the right password. Only a complete sign-in sets the count to 0, time does not. Every wrong code leaves a trace. The answer is always the same "no" |
| 2026-12-31 | After it, all sessions end. The old password with a right code opens only "set a new password", and that one must be different. A recovery code works in place of the code from the app, also for a normal sign-in |
| 2026-12-31 | The setup is finished when the first code is confirmed. Until then `POST /setup` may start again. After that it is closed for good |
| 2027-01-01 | Signing in asks for **email, password and code**. The sign-in screen gets a field for the email in round 2 |

## 2. Routes, and who may use them

| Route | Who | In | Out |
| --- | --- | --- | --- |
| `GET /setup` **(new)** | everybody | | `open`: yes or no. So the page knows if it shows the setup or the sign-in |
| `POST /setup` | everybody, until the setup is finished | email, password | 201, session. Later `409 setup_closed` |
| `POST /security/totp` | the unfinished owner | | The address for the QR code, and the text key. Again = a new secret |
| `POST /security/totp/confirm` | the unfinished owner | code | The 10 recovery codes, once. New session. `400 wrong_code` |
| `POST /auth/password` | everybody | email, password, code | `next`: `done` or `new_password`, session. `401 wrong_sign_in` |
| `POST /auth/recovery-code` | everybody | email, password, recovery code | The same, and how many codes are left |
| `PUT /security/password` | only who must set a new one | new password | `next: done`, new session. `400 same_password` |
| `GET /sessions` | signed in | | Each open session: when, how, last active, "this one" |
| `POST /auth/logout` | every session | | 204 |

- **Signed in, but not ready yet:** every other route answers `403 setup_not_finished` or `403 new_password_needed`. This comes from the row of the owner, not from the session. The normal check `SignedIn` is the strict one, so a later route is closed until somebody opens it on purpose.
- **Too many at once:** `503 busy` with `Retry-After`. It says nothing about the password.
- **Writing needs the header `X-CSRF-Token`** (Q24). The server calculates it from the session token and stores nothing: HMAC-SHA-256 with the name `enclave csrf 1`. `token_hash` is the plain SHA-256 of the same token, so the two are never the same. The page reads the value from a second cookie.
- **Cookies:** `__Host-enclave` (`Secure`, `HttpOnly`, `SameSite=Strict`) and `__Host-enclave_csrf` (the same without `HttpOnly`). Tried in Chromium on 2027-01-01: it takes both on `http://localhost`.

## 3. The tables

**`owner` gets four columns**

| Column | For |
| --- | --- |
| `setup_finished_at` | Empty = the setup may start again. Its own column, because feature 7 can remove the authenticator, and that must never open the setup again |
| `totp_secret_enc` | The secret of the app, locked with `server_master_key` |
| `totp_last_step` | The newest 30 seconds from which a code was used |
| `wrong_codes` | Wrong codes in a row with the right password |

**Three new tables, and what the server may do with them**

| Table | Columns | The server may |
| --- | --- | --- |
| `session` | `id`, `token_hash` (SHA-256, unique), `auth_method`, `created_at`, `expires_at`, `last_active_at`, `revoked_at` | read, add, change only `last_active_at` and `revoked_at` |
| `recovery_code` | `id`, `code_hash` (Argon2id, unique), `used_at` | read, add, change only `used_at` |
| `login_attempt` | `id`, `created_at`, `method`, `result`, `reason` | only add |

**What the database decides itself**

| Two requests at the same moment | The one command that decides |
| --- | --- |
| Bring the same code | `UPDATE owner SET totp_last_step = … WHERE totp_last_step < …`. Only one of them changes a row |
| Bring the same recovery code | `UPDATE recovery_code SET used_at = now() WHERE code_hash = … AND used_at IS NULL` |
| Bring the third wrong code | `SET wrong_codes = wrong_codes + 1`, and the same command sets `must_change_password` |
| Start the setup, or one starts and one confirms | `INSERT … ON CONFLICT … DO UPDATE … WHERE setup_finished_at IS NULL`, and the confirmation counts only for the secret that it has read |

Always first `owner`, then `session`. Otherwise two requests could wait for each other for ever.

## 4. What I need from features 4, 5 and 6 now

| Part | Now | Later |
| --- | --- | --- |
| `login_attempt` (6) | The small table above: each try with its reason. This is the trace that you asked for | Feature 6 adds the IP address and the country, reads it for lockouts, and deletes old rows |
| Audit log (4) | Nothing | One line `record_event(…)` at each of these places, in the same transaction: setup started, authenticator on, signed in, sign-in refused, tripwire, recovery code used, password changed, signed out |
| Alerts (5) | Nothing | Nothing changes here. `record_event` tells the worker after saving. "Lock the vault everywhere" becomes a live message of the tripwire event |

**One risk stays open until feature 6.** Nothing stops somebody with your email and password from guessing codes for hours. The tripwire fires after the third one, but then a lucky guess (3 in a million) could set a new password. With about 30 guesses a second that takes some hours. Today only this PC reaches Enclave and there is only test data. Feature 6 must limit this for the whole account, not only for one IP address. The owner decided how: codes from the app are refused for a while from every address, and a recovery code still works. It is in the handover, with the date by which it must be there.

## 5. Comparison with the approved screens

| Screen | On it | Where it comes from |
| --- | --- | --- |
| `Setup` | Email, password twice, "Setup opens once" | `POST /setup`. The page compares the two passwords. `GET /setup` |
| `SetupAuthenticator` | QR code, text key, code, **Back** | `POST /security/totp`, `/confirm`. Back and a reload make a new secret |
| `SetupCodes`, `AuthenticatorCodes` | 10 codes like `7K2M-Q9XT` | The answer of `/confirm` |
| `SignIn` | Password and code | `POST /auth/password`. **The email is missing in the picture** (decided, round 2) |
| `SignIn`, `SignInWrong` | "3 attempts left", "Active protections" | Feature 6 |
| `SignInCode` | Recovery code, "You have 8 codes left" | `POST /auth/recovery-code` needs the password too. The number comes only after the sign-in. Before it, it would tell a stranger something. For the phone step: feature 8 |
| `SecurityWindows`, "New password needed" | New password twice, **Save and go on** | `PUT /security/password`, and then you are in. **The sentence "The old password no longer works" is not right any more** (round 2) |
| `Security` | "8 of 10 left", signed-in devices | `GET /sessions` has the times. The number of codes and the IP come with feature 6, the name of the device with feature 8 |
| `AuthenticatorReset`, `AuthenticatorRemove` | Reset, remove, new codes | Feature 7, because they need step-up |

## 6. How the owner tries it

`docker compose exec api python tests/try_it.py 3` starts a second small server with `enclave_test`. It needs a phone with an authenticator app, and about 3 minutes.

1. You type a **test** password. A QR code and the text key appear. You scan it and type the first code.
2. The right sign-in, with the next code from your phone.
3. The same code again: refused. A wrong code: refused. The password alone: refused. The answer is always the same.
4. Three wrong codes: you are signed out everywhere, and the script shows the row in the database.
5. The way back: the old password with a right code opens only "new password". The same password again is refused. A new one works, and you are in.
6. One recovery code signs you in. The same one again: refused.
7. Your real `enclave` is the same before and after.

At the end: delete the entry "Enclave: test@example.com" in your app.

## 7. The owner's piece

`accepted_step` in `api/src/enclave/auth/totp.py`: is this code accepted? This, the last or the next 30 seconds, and not used before. About 5 lines. Before it, I explain how a code is made from the secret and the clock. The tests are there first, so you see at once if it works.

## 8. My calls, please check

1. `GET /setup` is new. Without it the page can't know what to show.
2. The owner password has at least 12 characters. The screens say nothing about it.
3. A used code with the right password counts like a wrong one: somebody may have watched you type it. A double click is harmless, because one wrong code alone does nothing.
4. A wrong code during the setup counts for nothing. There is nothing to protect yet.
5. After the tripwire, more wrong codes don't end the session in which you choose the new password. Otherwise the thief could keep you out.
6. The new password is the end of this sign-in. So it sets the count to 0.

## 9. Skills

| Skill | One thing that it changed |
| --- | --- |
| superpowers:brainstorming | The comparison of pictures and routes before the plan. It found the missing email field |
| software-design-philosophy | "What may this session do" was first a column in `session`. Now it comes from the owner, so it can never be out of date. And the strict check is the normal one |
| clean-architecture | The check of a code knows no database, no web and no clock: it gets the time as a number. So you can write it, and fixed examples can test it |
| data-intensive-systems | No "look first, then write". One command decides, and the order `owner`, then `session` is a rule |
| production-readiness | A sign-in holds no connection to the database while it waits for Argon2id. And the waiting line has an end |
| superpowers:writing-plans | The list "Review focus". It asked what happens when `server_master_key` is lost |

## Global constraints

- Argon2id: 64 MiB, 3 passes, 4 lanes. At most 2 at the same time, at most 20 wait. Measured here: 60 ms.
- TOTP: SHA-1, 6 digits, 30 seconds, a secret of 160 bits.
- Session: 256 random bits, 12 hours at most, 30 minutes without a click. The times are decided by the clock of the database.
- Everything that somebody types has a longest length: password 200, email 254, recovery code 20, code exactly 6 digits. Too long is a 422, before anything is calculated.
- Recovery codes: 10, each 8 signs without I, L, O and U, shown as `XXXX-XXXX`.
- Locked secrets start with the format number 1.
- Every refused sign-in ends with `raise Refused(401, "wrong_sign_in")`, and has a test that looks for its row.
- Right or wrong: the same work and the same number of commands to the database. Only then is the time the same.
- Never in a log, an error or an address: password, code, key, token, email address. Passwords are `SecretStr`.
- No DELETE for the server on any table.
- Tests and `try_it.py 3` use only `enclave_test`.

## Review focus

1. A double click on "Continue" sends the same code twice: one signs in, the other is refused, and the session stays (task 7).
2. Many sign-ins at once: `/healthz` still says "ok", and the line ends with 503 (tasks 3 and 7).
3. A reload or **Back** in the middle of the setup: it goes on with a new secret, and the old one is worth nothing (task 6).
4. A recovery code typed in small letters, without the line, or with O instead of 0. An email with a big first letter (tasks 7 and 8).
5. `server_master_key` is another one than before: an error with a code, also for a wrong password, and no count. It must never look like "wrong code" (task 7). Recovery codes still work (task 8).

---

### Task 1: The decisions in the spec

**Files:** `docs/spec/` 01, 02, 03, 04, 05, 06, 07, 08, 09, 10, 11, 12, `docs/handover.md`

- [x] **Step 1:** D36 at the end of `10-decisions.md`: the four decisions of section 1, the calls of section 8, and what it replaces (in D15 the tripwire after one wrong code).
- [x] **Step 2:** Correct every place that says something else. Look with: `grep -rnE "ripwire|wrong code|auth/totp|recovery-code|no owner exists|old password" docs/spec`. Q12, Q23 and Q24 become ✅.
- [x] **Step 3:** `handover.md`: delete the point of feature 3. Its second half (a wrong number on the phone blocks the owner's own address) moves to feature 8. New gaps: **4** the eight places of section 4. **6** the limit for the whole account, how it works, and that it must be in production before anything other than this PC can reach Enclave and before it holds real files. Old rows of `login_attempt` and `session`, "8 of 10 left" in `GET /security`. **7** what waits for step-up: a new or removed authenticator, new recovery codes, a normal change of the password; removing the authenticator must not open the setup; a passkey of an unfinished owner goes away when the setup starts again. **8** a recovery code needs the password, also after a passkey; no feature builds `DELETE /sessions/{id}` and `POST /sessions/revoke-others`. **18** without `server_master_key` the codes of the app stop working.
- [x] **Step 4:** Commit.

### Task 2: A secret that only the server can open

**Files:** `api/src/enclave/server_key.py` (new), `config.py`, `main.py`, `api/pyproject.toml`, `docker/dev_secrets.py`, `docker/check_compose.py`, `compose.yaml`, `secrets/README.md`, tests

**Produces:** `Settings.server_master_key: SecretStr`, `app.state.server_key: ServerKey`, and `ServerKey(text: SecretStr)` with `seal(secret: bytes, purpose: str) -> bytes` and `unseal(sealed: bytes, purpose: str) -> bytes`

Format 1: `0x01`, nonce (12), the locked data key (48), nonce (12), the locked secret with its tag. AES-256-GCM both times. The format number and the purpose belong to what is checked.

- [ ] **Step 1: Tests first.** What is locked can be opened. Twice the same secret looks different each time. One changed byte, another purpose, another key or another format number: refused. A fixed example from a file in `api/tests/examples/` opens, so format 1 stays readable. A secret file with 31 bytes or with no base64: the start stops and names `secrets/server_master_key`, never its content. `dev_secrets` makes it with 32 bytes. `check_compose`: only `api` gets it.
- [ ] **Step 2:** Write the code, see them pass, start both builds, commit.

### Task 3: Passwords, slow on purpose

**Files:** `api/src/enclave/auth/__init__.py`, `auth/passwords.py` (new), `errors.py`, tests

**Produces:** `Busy` in `errors.py` (503 `busy`, `Retry-After: 2`), `app.state.passwords: Passwords` with `async hash(text: SecretStr) -> str`, `async fits(text: SecretStr, hashed: str) -> bool`, `async hash_like(text: SecretStr, example: str) -> str` (the same salt and strength as the example, for the recovery codes)

- [ ] **Step 1: Tests first.** Right and wrong. The hash says 64 MiB, 3 passes, 4 lanes. `é` typed on a Mac and on Windows is the same password. While 10 wait, a small task of the same server runs on. Never more than 2 at the same time. Number 23 gets `Busy` at once.
- [ ] **Step 2:** Two threads of its own, and a counter for the line. See them pass, commit.

### Task 4: The code from the app

**Files:** `api/src/enclave/auth/totp.py` (new), `api/tests/unit/test_totp.py`

**Produces:** `new_key() -> str`, `setup_address(key: str, email: str) -> str`, `accepted_step(key: str, code: str, now: float, last_step: int | None) -> int | None`

- [ ] **Step 1: Explain** how a code is made from the secret and the clock.
- [ ] **Step 2: Tests first.** The examples of RFC 6238: key `12345678901234567890`, second 59 is `287082`, second 1111111109 is `081804`. This, the last and the next 30 seconds: the number of that step. Two steps away: `None`. The same step again, and an older one than the last used: `None`. A code with zeros in front.
- [ ] **Step 3: The owner's piece.** Leave `TODO(human)` with a hint in `accepted_step`, and stop here.
- [ ] **Step 4:** See them pass, commit.

### Task 5: The tables and their rights

**Files:** `api/alembic/versions/0002_sign_in.py`, `api/alembic/env.py`, `owner.py`, `auth/sessions.py`, `auth/recovery.py`, `auth/attempts.py` (new), `api/tests/integration/test_migrations.py`, `test_owner.py`

**Produces:** `Owner` with its new columns, `OwnerSession`, `RecoveryCode`, `LoginAttempt`

- [ ] **Step 1: Tests first.** The list `SERVER_MAY` also knows rights on single columns. The server can't move the end of a session, can't delete an attempt and can't read one. A recovery code that is not hashed is refused. Two sessions with the same fingerprint are refused. `wrong_codes` never gets below 0. Up, down and up again, also with an owner in the table.
- [ ] **Step 2:** Write the migration, see them pass, commit.

### Task 6: The session, and the first setup

**Files:** `auth/sessions.py`, `auth/setup.py` (new), `auth/recovery.py`, `errors.py`, `main.py`, `api/tests/browser.py` (new), `api/tests/save_routes.py`, `api/openapi.json`, tests

**Produces:** `start_session(session, response, method)`, `end_all_sessions(session)`, the checks `SignedIn`, `SettingUp`, `ChoosingPassword`, `AnySession`, the routes of the setup, `GET /sessions`, `POST /auth/logout`, and the test browser `Browser`

- [ ] **Step 1: The test browser.** It keeps the cookies itself, because a normal client does not send a `Secure` cookie over `http`. It refuses a session cookie that is not `Secure`, `HttpOnly` and `SameSite=Strict`.
- [ ] **Step 2: Tests first, the session.** 29 minutes without a click: in. 31: out. 12 hours: out. The database holds only the fingerprint. Without the header `X-CSRF-Token`, or with the one of another session: `403 csrf_failed`, and nothing is written. **The value for `X-CSRF-Token` is not `token_hash`, and it is nowhere in the database.** After logout the old cookie is worth nothing. A list says for every route who may use it, and a route that is not on the list makes the test fail.
- [ ] **Step 3: Tests first, the setup.** Start, secret, code, 10 codes, and `GET /sessions` works. Before the code: only the setup of the authenticator. Start again with another email: the first session is out, and its secret is worth nothing. After the code: `409`, also with the old session. Two starts at the same moment: one owner, one session. One starts again while the other confirms: never a finished owner with the wrong secret. The session has a new token after the code.
- [ ] **Step 4: The 422 answer.** No `HTTPValidationError` in the list of all routes, and `ErrorBody` for each route with input. A short password, a wrong email: 422 without what was typed.
- [ ] **Step 5: The longest lengths.** A test goes through the list of all routes: every text that somebody can send has a `maxLength`. So tasks 7 to 9 and every later feature can't forget it. And a password of 201 signs is a 422 without one calculation of Argon2id, for each route with a password (here the setup, in tasks 7 to 9 the others).
- [ ] **Step 6:** Write the code, save the list of routes, see them pass, commit.

### Task 7: Sign in with password and code

**Files:** `auth/sign_in.py` (new), tests

**Produces:** `POST /auth/password`, and one function that both ways to sign in share: what was right goes in, and it writes the trace, counts, fires the tripwire or starts the session

- [ ] **Step 1: Tests first.** The right sign-in, and the count is 0. Wrong email, wrong password, wrong code, used code, no owner yet, unfinished owner: the same 401 with the same text, and each one has its row with the right reason. The password alone: 422, and nothing is checked. Two wrong codes, an hour later the third: tripwire. Two wrong, one complete sign-in, two wrong: no tripwire. A wrong password between them changes nothing. The third one: every session is out, `must_change_password` is set. Ten more wrong codes: the session that chooses a new password stays.
- [ ] **Step 2: Tests first, at the same moment.** The same code five times: one is in. Three wrong codes: the count is 3, and it fires once.
- [ ] **Step 3: Tests first, what nobody may notice.** Wrong email, wrong password and wrong code: the same number of hashes and of commands to the database. 30 at once: `/healthz` answers in under a second, with only one connection to the database. Another `server_master_key`: 500 with a code, also for a wrong password, and the count stays.
- [ ] **Step 4:** Write the code, see them pass, commit.

### Task 8: Sign in with a recovery code

**Files:** `auth/recovery.py`, `auth/sign_in.py`, tests

- [ ] **Step 1: Tests first.** It works once, and 9 are left. The second time: refused, and it counts like a wrong code. Small letters, no line, `O` for 0, `I` and `L` for 1. Without the right password it is not used up. Five times at the same moment: one is in. A wrong code and a wrong password take the same number of hashes. It works with another `server_master_key`.
- [ ] **Step 2:** Write the code, see them pass, commit.

### Task 9: The new password after the tripwire

**Files:** `auth/new_password.py` (new), tests

- [ ] **Step 1: Tests first.** The old password with a right code, or with a recovery code: `next` is `new_password`, and every other route is `403 new_password_needed`. The same password again: refused. A new one: `done`, the count is 0, a new token, all other sessions are out, and the old password is worth nothing. Without the tripwire the route is closed.
- [ ] **Step 2:** Write the code, see them pass, commit.

### Task 10: The command to try it

**Files:** `api/tests/try_it.py`, `api/tests/tries/report.py`, `api/tests/tries/sign_in.py` (new), `api/tests/integration/test_try_it.py`, `api/pyproject.toml`, `README.md`

- [ ] **Step 1: Tests first.** With a made-up phone that calculates the codes: it runs twice, ends with 0, and `enclave` is the same before and after. A wrong answer in the middle is shown as `WRONG`. A mistyped code at the setup: it asks again.
- [ ] **Step 2:** The steps of section 6. The wrong codes come from the script, and it makes sure that they are really wrong. Commit.

### Task 11: Review, checks, note

- [ ] **Step 1:** `clean-code` as a review of the whole branch. Break every rule once on purpose, to see that a test notices it.
- [ ] **Step 2:** Every command under "All checks" ends with 0. Also once with an empty database.
- [ ] **Step 3:** The note `docs/features/03-password-and-code.md` with the part "Skills", `README.md`, the box in `docs/plans/backend.md`, commit.

The next steps have no box, because git and GitHub show them: push, green, merge into `dev`, green, the owner's test, the owner's yes, `production`.
