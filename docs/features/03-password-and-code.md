# 03 · Password and code

## What it does

You set up Enclave once: email, password, authenticator app, ten recovery codes. After that you sign in with the email, the password and a code, all three together. Three wrong codes in a row with the right password sign you out everywhere, and you must choose a new password. There are no screens yet: `python tests/try_it.py 3` lets you try it with your own phone.

## How it works

- **The logic in plain words**
  - **The setup is open until the first code.** Until then, `POST /setup` may start again and replaces the unfinished owner. After that it is closed for good.
  - **A "no" never says why.** Wrong email, wrong password, wrong code and used code get the same answer after the same work. The real reason is only in the table `login_attempt`.
  - **A code works once.** The database remembers the 30 seconds from which a code was used, and only a newer one is good.
  - **The tripwire.** Who has the right password and a wrong code is perhaps a thief. The third one in a row ends all sessions. Only a complete sign-in sets the count back to 0, time does not. Afterwards the old password and a right code open only "choose a new password", and it must be another one.
  - **A recovery code** works in place of the code from the app, once, and needs the password too. A wrong one counts for the tripwire.
  - **A session** lasts at most 12 hours, and 30 minutes without a click. The browser has the token, the database only its fingerprint.
  - **Calculating a password is slow on purpose:** 64 MiB of memory each time. Two at once, 20 may wait, and the next one hears "busy". No connection to the database is held while it waits.
  - **Two requests at the same moment:** one command in the database decides. Everybody locks `owner` first, then the other tables, so nobody waits for ever.
- **Data:** `owner` gets `setup_finished_at`, `totp_secret_enc`, `totp_last_step` and `wrong_codes`. New tables: `session`, `recovery_code`, `login_attempt`. The server can't delete a row in any of them, can't make a session longer, and can't read an attempt.
- **API:** 9 new routes.

| Route | Who may use it |
| --- | --- |
| `GET /setup` | everybody. It says only if the setup is open |
| `POST /setup` | everybody, until the setup is finished |
| `POST /security/totp`, `POST /security/totp/confirm` | the owner in the setup |
| `POST /auth/password`, `POST /auth/recovery-code` | everybody |
| `PUT /security/password` | the owner after the tripwire |
| `GET /sessions` | who is signed in |
| `POST /auth/logout` | every session |

- **Files:** `api/src/enclave/auth/` has one file for each subject: `setup.py`, `sign_in.py`, `new_password.py`, `sessions.py`, `recovery.py`, `totp.py`, `passwords.py`, `attempts.py`, `fields.py` (what somebody may type) and `parts.py` (what the routes need from the server). `server_key.py` locks small secrets.

**For the next features**

| You want to | Do this |
| --- | --- |
| Make a route only for the signed-in owner | A parameter `visitor: SignedIn`, and a line in `WHO_MAY` in `api/tests/integration/test_sessions.py`. Without that line a test fails |
| Say "no" and undo everything | `raise Denied(403, "some_word")` |
| Say "no" and keep what was written | `raise Refused(401, "some_word")` |
| Show these answers in the list of routes | `responses=may_answer(401, 403, 422)` |
| Take something that somebody types | A class that inherits `Input` from `fields.py`. Every text needs a longest length, or a test fails |
| Lock a small secret that the server must read again | `parts.server_key.seal(secret, purpose)` and `unseal`, each subject with its own purpose |
| Write audit events (feature 4) | The eight places with their files are in `docs/handover.md` |
| Test as the signed-in owner | The fixtures `phone` and `recovery_codes`, `Browser(app)`, and the steps in `api/tests/signing_in.py` |

## Security notes

| What could go wrong | What stops it |
| --- | --- |
| Somebody has only the password | No route takes it alone. It is a 422 before anything is checked |
| Somebody has the password and guesses codes | The tripwire after 3. **But it does not stop the guessing:** see "Open questions" |
| Somebody learns from the time which of the three was wrong | The same work each time. Measured with the app: 86 to 87 ms for each. With a recovery code: 151 to 152 ms |
| Somebody saw a code and uses it again | A used code is refused, also when both requests come at the same moment |
| A thief reads the database | Passwords and recovery codes are Argon2id hashes, sessions are fingerprints, and the key of the app is locked with `secrets/server_master_key` |
| Another website sends a request in your name | The cookie is `SameSite=Strict`, and every change needs the header `X-CSRF-Token`. Its value is never the same as the fingerprint in the database |
| A script on the page steals the session | It can't read the cookie (`HttpOnly`) |
| The thief keeps you out after the tripwire with more wrong codes | They no longer end the session in which you choose the new password |
| Very long or strange text makes the server slow or breaks it | Each text has a longest length. Digits of other alphabets and half a letter are a 422 |
| A later route forgets to ask who it is | A test goes through all routes and needs a line for each one |
| `server_master_key` is lost or wrong | An error with a code, and nothing counts. It never looks like "wrong code". Recovery codes still work |

- This feature writes no audit events and sends no alerts. They start with features 4 and 5.

## How to test it by hand

1. `docker compose exec api python tests/try_it.py 3`. It needs a phone with an authenticator app and about 3 minutes. **Type only a test password.** It uses the database `enclave_test`, and at the end it shows that your own `enclave` is the same as before.
2. Try to break it there: type a wrong code in the setup, type the code from before, choose a password with 5 signs, choose the same password again, or stop with Ctrl+C in the middle and start again.
3. Afterwards the script prints two commands. They show each try with its real reason, and that nobody can read the password.
4. `curl.exe -i -X POST http://localhost:5173/api/v1/auth/password -H "Content-Type: application/json" -d "{}"` says 422 and names the missing fields.
5. At the end, delete the entry "Enclave: test@example.com" in your app.

## Tests added

- **server (206 new, 296 together):** the setup, also when two people start it or when one starts while the other confirms; each wrong try with its reason; the tripwire, also with three wrong codes at the same moment; the same code five times at once; recovery codes; the new password; how long a session lives; who may use which route; the same work for each "no"; 30 sign-ins at once while the health check still answers; the try-it command itself with a made-up phone.
- **scripts (2 new, 63 together):** the new secret file, and that only the server gets it.
- The examples of RFC 6238 test the code from the app. A fixed example keeps the format of locked secrets readable.
- **48 rules were broken on purpose, one after another.** The first time, 6 of them went unnoticed. The code was right, but the tests were too weak. They are better now, and all 48 are noticed.

All commands are in `README.md` under "All checks".

## Skills

| Skill | One thing that it changed |
| --- | --- |
| superpowers:brainstorming | It compared the screens with the routes before the plan, and found that the sign-in has no field for the email |
| software-design-philosophy | What a session may do comes from the row of the owner, so it is never out of date. The strict check is the normal one |
| clean-architecture | The check of a code knows no database, no web and no clock. So fixed examples can test it |
| data-intensive-systems | No "look first, then write": one command decides |
| production-readiness | A sign-in holds no connection while it waits for the slow calculation, and the waiting line has an end |
| clean-code | In the code: a "no" that is undone has its own name, `Denied`. In the review: "is the setup still open" stood in two places, now it has one |
| superpowers:writing-plans | The list "Review focus". It asked what happens when `server_master_key` is lost |
| superpowers:executing-plans | A diary of my decisions while building. The next part comes from it |
| superpowers:test-driven-development | Breaking the rules on purpose showed a weak test: a session that stays open after the tripwire would have gone unnoticed |
| superpowers:verification-before-completion | I measured the time of each "no" on a running server, and did not only count the work |

The review of the branch was done by the same Claude that wrote it.

## What is different from the plan

- **The server counts the wrong codes itself,** while it holds the row of the owner. The plan wanted one command for it. The result is the same: nobody else can count at that moment.
- **An unfinished setup answers a sign-in faster** than the other "no". It tells nobody anything, because `GET /setup` says it too.
- **After the setup, the routes for the app and the password say `step_up_needed`.** Feature 7 opens them.
- **Half a letter is wrong input (422).** The plan did not think of it.
- **The code is checked with `[0-9]{6}` and not with `\d{6}`.** `\d` also takes the digits of other alphabets, and then the comparison breaks with an error 500. The owner asked for it, with a test.

The decisions of the owner are D36 in `docs/spec/10-decisions.md`.

## Open questions or follow-ups

The first three are in `docs/handover.md`, the last one in `docs/spec/06-ui-screens.md`.

- **Before Enclave can be reached from outside, and before it holds real files:** a limit for the whole account (feature 6). Until then, somebody with your email and password can guess codes for hours.
- A request has no longest size as a whole yet, and anybody can fill the waiting line for passwords (feature 6).
- Signing in again in the same browser leaves the old session open for up to 30 minutes (feature 8).
- Round 2, the screens: the sign-in gets a field for the email, and the sentence "The old password no longer works" goes away.
