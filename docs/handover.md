# Handover: what the spec does not say

For everybody who plans or builds a feature. Written on 2026-12-31, before the first line of app code.

**How to use it:** when you start a feature, read "Decided" and look for its number in the two lists below. Raise an open point with the owner **before** you write the plan. When a point is solved, put the answer into the spec, add an entry to `spec/10-decisions.md`, and delete the point here.

## Decided by the owner

- **Only free accounts:** free Google Drive and free MEGA. Never plan around a paid account. S4 stays in the spec and is not used now.
- **The main pool** (2026-12-28): `spec/docs/2026-12-28-main-pool-design.md`. It is worked into the whole spec.
- **All 70 screens** (2026-12-28). Build from the pictures in `spec/design/`. The canvas behind the link in `spec/06-ui-screens.md` is private to the owner.
- **Enclave runs on the owner's PC first** (2026-12-29), only for their own devices, through Tailscale. A server of its own comes later. Which one is parked.
- **Updates, backups and monitoring:** `spec/docs/2026-12-28-updates-and-server-design.md`. Approved are only the rows "from feature 1" in its section 8. The rest waits. Bring it up before features 5, 6, 8, 11 and 18, because they need it.
- **Code folder and venv** (2026-12-31): decision D30.

## Only the owner can decide

| Before | Question |
| --- | --- |
| Feature 3 | One mistyped code already fires the tripwire, and a wrong number on the phone blocks the IP address, which is often the owner's own at home. What happens after one honest mistake, and how does the owner get back in? |
| Feature 8 | Approving a new device needs a phone that is signed in. But the phone is signed out after 30 minutes, and a request ends after 2 minutes, which also fires the tripwire. How does the owner approve then? |
| Feature 9 and 12 | After 15 minutes without a click the vault locks. That also stops a long upload and a running video. Should they count as activity? |

## Known gaps, by feature

These are not in `spec/11-open-questions.md`.

- **2:** the server does not show `openapi.json`, because a list of all addresses helps an attacker. `npm run gen:api` needs that list. `create_app().openapi()` still makes it (tried), so write it to a file, or show it only in `dev`.
- **3 and 16:** the page for the receiver of a share must show the file name before the password, but the API gives it only after the unlock.
- **8:** a session cookie can't be set over a WebSocket. It needs an HTTP route "complete sign-in" and a token for the time before the session. A bug inside a WebSocket gets no code like `E-7Q4K` yet, because `AnswerMiddleware` handles only HTTP. ESLint refuses `caches`, so the service worker needs an exception.
- **8 and 10:** "Sign out everywhere" on the phone has no route that also ends the phone's own session.
- **9:** changing the vault key has no place in the build plan, no key version, and no rule for a change that stops halfway. It also needs the recovery key typed in, or a new kit. `POST /vault/recovery` is public but happens after sign-in. `POST /setup` is open to the first visitor.
- **10:** "Passkey to open" can be bypassed: the flags of `PATCH /folders/{id}` need only a session, and so does a move to a folder with the same storage rule. `/folders/tree` and `/starred` also show locked items.
- **12:** the file id is part of each encrypted chunk, but it is missing in `POST /uploads` and in `upload_session`. `manifest_enc` has no key and no defined content. Going on after a stop by "hash of the first chunk" can't work with random nonces. `clean_uploads` forgets pieces that are already on the clouds. The server learns the exact file size.
- **14:** the strict page rules (CSP) block the PDF preview through `blob:`. Chrome can't show HEIC photos of an iPhone.
- **15:** stars are encrypted in `02` but plain in `04`. "Keep history", "Sync now" and the recent list on the page "All files" have no route or column.
- **16:** only the hash of a share link is stored, so "Copy link" later is impossible. Not defined: how long an unlocked share stays open, and what counts as a download.
- **17:** the weekly full check downloads the whole pool. That can use up MEGA's download limit (see "Solve first" in feature 17 of `spec/07-build-plan.md`).
- **18:** the backups leave out `secrets/`. Old backups keep keys that were deleted on purpose, because no rule says when a backup is deleted.

## Good to know

- `zfec` (feature 12) has no ready package for Python 3.14, but it builds and works with `gcc` and `libc6-dev` (tried on 2026-12-31). So it needs a build stage in `api/Dockerfile`.
- Without a secret file, Docker Compose only warns, and Docker makes an empty **folder** with that name. `docker/dev_secrets.py` repairs that. The server must check its secret files itself when it starts (feature 2).
- `httpx2` is the maintained continuation of `httpx`. The spec still says `httpx`.
