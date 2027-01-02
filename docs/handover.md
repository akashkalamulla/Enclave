# Handover: what the spec does not say

For everybody who plans or builds a feature.

**How to use it:** when you start a feature, read "Decided" and look for its number in the two lists below. Raise an open point with the owner **before** you write the plan. When a point is solved, put the answer into the spec, add an entry to `spec/10-decisions.md`, and delete the point here.

## Decided by the owner

- **Only free accounts:** free Google Drive and free MEGA. Never plan around a paid account. S4 stays in the spec and is not used now.
- **The main pool** (2026-12-28): `spec/docs/2026-12-28-main-pool-design.md`. It is worked into the whole spec.
- **All 70 screens** (2026-12-28). Build from the pictures in `spec/design/`. The canvas behind the link in `spec/06-ui-screens.md` is private to the owner.
- **First the whole backend, then the screens** (2026-12-31): D31. The order and where we are: [`plans/backend.md`](plans/backend.md).
- **Own branch, then `dev`, then the owner's test, then `production`, in a public repository** (2026-12-31): D32.
- **Small updates come in regularly, big ones only after the owner's yes** (2026-12-31): D33. The log: the issues on GitHub with the label `big-update`.
- **The skills are part of every feature** (2026-12-31): D34.
- **Where the real Enclave runs, updates, backups and monitoring:** `docs/private/2026-12-28-updates-and-server-design.md`. This file is only on the owner's PC, not in git. Approved are only the rows "from feature 1" in its section 8. The rest waits for the owner's yes. Its questions for the backend are in the table below. Bring it up again before the screens of feature 8, and before feature 18.
- **Code folder and venv** (2026-12-31): decision D30.

## Only the owner can decide

| Before | Question |
| --- | --- |
| Feature 8 | Approving a new device needs a phone that is signed in. But the phone is signed out after 30 minutes, and a request ends after 2 minutes, which also fires the tripwire. How does the owner approve then? And a wrong number on the phone blocks the IP address, which is often the owner's own at home. What happens after one honest mistake? |
| Feature 11b and 11c | Google ends the sign-in of a test app after 7 days (Q26). The idea is one small Google app for each account. The owner must try it with one test account first (private design, section 3). The owner also needs test accounts at Google and MEGA |
| The screens of 9 and 12 | After 15 minutes without a click the vault locks. That also stops a long upload and a running video. Should they count as activity? |

## Before anybody else can reach Enclave

**And before the first share link goes to another person** (decided by the owner on 2027-01-01 and 2027-01-02, D39). It is a must in the build plan too, at features 16 and 18.

- **The country and Tor checks,** with one switch "private or public". Today they would only lock the owner's own devices out. They need a free MaxMind account of the owner, the job `refresh_blocklists`, and the column `country`. A block by them leaves its trace through `leave_trace`, like a lock.
- **Strangers can fill the line of the passwords** (2 at work, 20 in line), with very many addresses. Then the owner hears "busy" for a while. Nothing is built for that now.
- **Nobody cuts off a slow sender.** 300 requests that never finished were all still open through Caddy after 80 seconds (tried on 2027-01-02). It did no harm, so nothing is built for it now.

## Known gaps, by feature

These are not in `spec/11-open-questions.md`.

- **6, a limit for the whole account** (decided by the owner on 2027-01-01). Until it is built, somebody with the email and the password can guess codes for hours, also after the tripwire, and a lucky guess could set a new password.
  - After too many wrong codes, codes **from the app** are refused for a while, **from every address**. A limit for one address is not enough, because a thief can use many.
  - A recovery code still works in that time, and later a passkey too, because nobody can guess those. So a thief can't guess for hours, and can't lock the owner out either.
  - For the builder: the answer stays the same general "no". A special answer would tell the thief that the password is right.
  - **It must be in production before anything other than the owner's PC can reach Enclave, and before Enclave holds real files.**
- **6, the whole request has no longest size yet.** Each typed text has one, but the server first reads the whole request into its memory. So one huge request can fill it, also without a sign-in. It needs a limit for every route (413), and the routes for the pieces of a file (feature 12) a larger one of their own. **It must be there at the same time as the limit for the whole account.**
- **6:** anybody can fill the waiting line for passwords (2 at work, 20 in line). Then the owner gets `503 busy` too. The limit for one address must come before the calculation.
- **6, the audit log** (decided by the owner on 2027-01-01, D37). Entries stay forever, so a stranger must not be able to make the log longer without end.
  - **Blocked requests get one entry for each address in a period of time,** not one for each request. This counts for every reason: a lockout, a ban, the country, Tor or a VPN. The alert comes with that entry.
  - Every single try stays in `login_attempt`, where old rows can be deleted. The chart of blocked attempts and "5 tries" count there.
  - The period is 24 hours, and very many addresses share one joint entry (D39).
  - Feature 6 also fills the column `ip`, and adds the search of `GET /audit` by address.
- **6, alerts** (D38): a lockout and a block use the switch `sign_in_failed`. Their kinds need a text in `api/src/enclave/alerts/letters.py`, a test fails without one. The IP then belongs into the texts.
- **6:** nobody deletes old rows of `login_attempt` and `session` yet. "8 of 10 left" on the Security page needs a field in `GET /security`.
- **7:** these wait for step-up: a new or removed authenticator, 10 new recovery codes, a normal change of the password. Until then, who loses the phone has only the recovery codes, and who closes the page before the codes are saved has none. Removing the authenticator must never open `POST /setup` again: that is why `setup_finished_at` is a column of its own. And a passkey of an unfinished owner must go away when the setup starts again.
- **7, from feature 6** (D39): `PUT /security`, `ip_ban` and its routes, and the switches of the strict login rules. A ban blocks like a lock for `leave_trace`: at most one entry in 24 hours. And a wrong passkey counts as a try, through `counted_try`.
- **7, alerts** (decided by the owner on 2027-01-01, D38):
  - `PUT /alerts/rules` and `PUT /alerts/channels` need step-up. **A change there sends an alert itself, the way it was set before,** also to the old address. So nobody can switch the alarm off quietly.
  - The owner can then correct the email address. Until then, one that is written right but is the wrong one (`ana` instead of `anna`) stays as it is. The new address goes through the same check as in the setup: the type `Email` in `api/src/enclave/auth/fields.py`.
  - The emails explain "the brake": three wrong codes on purpose, to sign everybody out. With a normal change of the password there is a better advice, so these texts must change.
  - `authenticator_added` then also means a new app. Its text "Enclave is set up" is wrong there.
- **8:** fills the column `device` of the audit log, and adds the search by device to `GET /audit`. The rule "new device, country or network" knows nothing about a country before the country check exists (D39).
- **8, alerts** (D38): push is a second row in `alert_channel`, and the switch for a new device a row in `alert_rule`. The texts get the device, and "sign out the others" in place of the brake. High priority means that the phone shows it also in "Do Not Disturb". The live line is only for a full session, so waiting for an approval needs another way in.
- **8:** a recovery code always needs the password, also after a sign-in with a passkey. Who signs in again in the same browser leaves the old session open for up to 30 minutes, so the list of devices shows this browser twice. No feature in the build plan makes `DELETE /sessions/{id}` and `POST /sessions/revoke-others` ("Sign out" and "Sign out other devices").
- **3 and 16:** the page for the receiver of a share must show the file name before the password, but the API gives it only after the unlock.
- **8:** a session cookie can't be set over a WebSocket. It needs an HTTP route "complete sign-in" and a token for the time before the session.
- **8, the screens:** ESLint refuses `caches`, so the service worker needs an exception.
- **8 and 10:** "Sign out everywhere" on the phone has no route that also ends the phone's own session.
- **9:** stored keys, names and chunks have no format number. With one, old files stay readable when a format changes (private design, section 8). Changing the vault key has no place in the build plan, no key version, and no rule for a change that stops halfway. It also needs the recovery key typed in, or a new kit. `POST /vault/recovery` is public but happens after sign-in. `POST /setup` is open to the first visitor.
- **10:** "Passkey to open" can be bypassed: the flags of `PATCH /folders/{id}` need only a session, and so does a move to a folder with the same storage rule. `/folders/tree` and `/starred` also show locked items.
- **11 to 15, jobs in the queue** (D38, `api/src/enclave/queue.py`):
  - A job is stopped after 100 seconds. If it ran longer than 120, it would start a second time next to itself (tried on 2027-01-01). So long work is cut into short jobs, or it runs as a timed job with its own longest time (`api/src/enclave/worker/clock.py`).
  - A job is only a name, and when it fails it does not come again. So what is still to do must stand in the database, like the alerts do. Then the next job finds it.
  - All jobs, the alerts and the clock are one program. Work that calculates for long, like the hash of a big piece, belongs into a thread (`asyncio.to_thread`). Otherwise everything else stands still meanwhile.
- **12 and 16:** add the groups `files` and `sharing` to `GET /audit`. An entry holds only the id of a file, never its name. 12 also adds the search by file id.
- **12, the longest request** (D39): 64 KB for every route, in `api/src/enclave/body_limit.py`. The chunks of an upload need a larger limit of their own.
- **12:** the file id is part of each encrypted chunk, but it is missing in `POST /uploads` and in `upload_session`. `manifest_enc` has no key and no defined content. Going on after a stop by "hash of the first chunk" can't work with random nonces. `clean_uploads` forgets pieces that are already on the clouds. The server learns the exact file size.
- **14, the screens:** the strict page rules (CSP) block the PDF preview through `blob:`. Chrome can't show HEIC photos of an iPhone.
- **15:** stars are encrypted in `02` but plain in `04`. "Keep history", "Sync now" and the recent list on the page "All files" have no route or column.
- **16:** only the hash of a share link is stored, so "Copy link" later is impossible. Not defined: how long an unlocked share stays open, and what counts as a download.
- **17:** the check of the audit log names only the first break. So a broken log stays broken, and a second change later in it is not seen. The signed copy must also hold the newest number. And when the check answers with an error and not with a number, that counts as broken too: an impossible time in an entry does that.
- **17, alerts** (D38): `GET /alerts/delivery` finds everything in `alert_delivery`. Emails count by `sent_as`, because one email can hold many entries. The daily digest is a switch that starts off.
- **17:** the weekly full check downloads the whole pool. That can use up MEGA's download limit (see "Solve first" in feature 17 of `spec/07-build-plan.md`).
- **18:** the backups leave out `secrets/`. Without `server_master_key` the codes of the authenticator app stop working, and only the recovery codes are left. Old backups keep keys that were deleted on purpose, because no rule says when a backup is deleted. The live Enclave must show open big updates and the end of repairs (D33) in `enclave status` and in its alerts. And GitHub stops weekly jobs in a public repository after 60 days without activity: then the log of D33 stands still, and nobody hears about it. The live phase needs an answer to that.
- **18, the real mail account** (D38). Today `smtp_url` is only `smtp://HOST:PORT`, for the test mailbox. A real account needs:
  - TLS and a sign-in, and a sender address that belongs to this account.
  - An account of its own, which holds no pieces of files. A closed account must never take both.
  - Room for about 300 emails a day: three kinds are collected (wrong passwords, the right password with a wrong code, locks), with at most 96 a day for each. Very many addresses make at most 24 more (D39).
  - **The owner's mailbox needs a second step of its own when signing in.** Who can read it learns from an email that a password was right.
  - Somebody must look if the first email really arrived: "delivered" only means that the mail server took it.
  - A restored backup sends the alerts again that waited in it.
- **18, a way back when the audit log takes no new entry** (decided by the owner on 2027-01-01). The log can be damaged so that no new entry can be written. For example, `audit_head` stands one number back, and then the next number is already taken. From then on every sign-in answers with an error 500, and the owner can't get in either. That is right, because nothing may happen without an entry. But there is no way back yet.
  - Enclave needs a command on the server for this. It keeps the old entries, and it leaves an entry itself.
  - **It must be there before Enclave holds real files.**
  - Ask the owner about it before the plan.
- **18, who tells the address of a visitor** (D39): today Caddy believes the PC itself and Docker, because only Tailscale Serve stands in front of it. When something else stands there, or nothing, the trusted ranges in `api/src/enclave/ip.py` and in the `Caddyfile` must be exactly that. Otherwise everybody can make up an address.
- **18, after a restart of the PC or of Docker,** no part is sure to start again by itself. Only the worker has a rule, and `restart: on-failure` counts only for a program that ended with an error. The live build needs a rule for every part, like `unless-stopped`. `docker/check_compose.py` asks for `on-failure` today, so it changes too.

## Good to know

- `zfec` (feature 12) has no ready package for Python 3.14, but it builds and works with `gcc` and `libc6-dev` (tried on 2026-12-31). So it needs a build stage in `api/Dockerfile`.
- Without a secret file, Docker Compose only warns, and Docker makes an empty **folder** with that name. `docker/dev_secrets.py` repairs that. The server checks its secret files itself when it starts.
- `httpx2` is the maintained continuation of `httpx`. The spec still says `httpx`.
- A migration has the same limit of 30 seconds for one SQL command as the server (`api/src/enclave/db.py`). A later migration on a big table may need its own, longer limit.
- An update of Redis goes only one way. 8.12 reads the data of 8.8, but as soon as 8.12 writes its base file anew, 8.8 no longer starts with it (tried on 2026-12-31). So feature 18 needs a backup before each update, also before a small one.
- Round 2, the sign-in page (D39): before the first try it asks `GET /auth/tries`. `127.0.0.1` in the log means the PC where Enclave runs. And no page says "Only Sri Lanka allowed" or "Tor exits blocked" before these checks exist: the places are marked in `spec/06-ui-screens.md`.
- Round 2: the robot browser opens the real build at port 8080, but `PUBLIC_ORIGIN` is the port on the PC (8090). So the live line refuses it, until the robot uses the same address.
- `create_app().openapi()` makes the list of all routes, although the server does not show it (tried).
- This repository uses git's newer id type, SHA-256 (64 characters). GitHub has it since December 2026, still as a preview. A copy made with a plain `git init` has the old type, and the two can't be mixed: use `git clone`.
