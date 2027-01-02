# Round 1: the backend

First the backend of all features, then the screens (D31 in [`10-decisions.md`](../spec/10-decisions.md)). This list is the order, and it shows where we are.

What a feature needs is in [`07-build-plan.md`](../spec/07-build-plan.md): its lines "Backend", "Tests first" and "Decide first". Its open points are in [`handover.md`](../handover.md).

## Rules of this round

1. **Only the backend.** No new page. The page of feature 1 and its tests stay as they are.
2. **Compare with the screens before you plan.** [`06-ui-screens.md`](../spec/06-ui-screens.md) names the screens of each feature and links their pictures. Every number, button, state and message on them needs a route or a field. Put this comparison into the plan of the feature, and ask the owner about everything that is missing.
3. **Save the list of all routes** in `api/openapi.json`. A test fails when the file is old. The running server does not show this list.
4. **A test browser plays the page.** It signs in, makes keys, and encrypts names and chunks. It lives in `api/tests/`, because `api/src/` must never be able to decrypt a file or a name. Save its fixed examples (key, input, result) as files: the real page must pass the same ones in round 2.
5. **One command to try a feature:** `docker compose exec api python tests/try_it.py 3` for feature 3. It plays the test browser against the running server and says every step in plain words. It works as often as the owner likes, and it ends with what they can look at themselves, for example the test mailbox or a row in the database. Where the spec wants the owner's phone or a real account, it asks for it. Feature 2 makes the first version.
6. **Only test accounts and test files,** never the owner's real Google or MEGA accounts.
7. **A "no" that must stay in the database: `raise Refused(401, "wrong_sign_in")`** (from `enclave.errors`). What the request wrote is saved first, then the answer goes out. It works in a route and in a check before the route. **Features 3, 4 and 6 need it:** a refused sign-in must leave its `login_attempt`, its audit event and its alert. Every other error, also `HTTPException`, undoes everything that the request wrote. That is right for a real failure, but it would lose the trace of a refused sign-in. For every refused sign-in, write a test that looks for the row. Examples are in `api/tests/integration/test_db.py`.

## The order

Each box is one branch from the newest `dev`, with its own plan and its own test by the owner. It is checked on that branch, when everything is built, all checks pass on the PC and the note in `docs/features/` is written. The rest is not in this list, because git knows it: `git branch --no-merged dev` shows what is not in `dev` yet, and `git log --oneline origin/production..origin/dev` shows what waits for the owner's test.

### Phase 1 · Foundation

- [x] **1 · Docker stack and first page** · `feature/01-docker-stack`
  The owner looked at the page and is fine with it. [Its plan](2026-12-31-feature-01-docker-stack.md).
- [x] **2 · Database** · `backend/02-database`
  Done when a migration makes the table `owner`, the server's own role can't change a table, and the server does not start without a secret file and names the missing one.
- [x] **3 · Password and code** · `backend/03-password-and-code`
  Done when the command signs in with the password and a code from the owner's real authenticator app, and refuses a wrong code, a used code and the password alone.
- [x] **4 · Audit log** · `backend/04-audit-log`
  Done when the owner changes one row by hand in `psql`, and the check names exactly this row.
- [x] **5 · Worker and alerts** · `backend/05-worker-and-alerts`
  Done when a failed sign-in puts an email into the test mailbox and sends a live message over the WebSocket.
- [x] **6 · Lockouts** · `backend/06-lockouts`
  Done when five wrong passwords lock the sign-in for this address and send an alert.
- [ ] **7 · Passkeys** · `backend/07-passkeys`
  Done when a passkey of the test browser signs in, and a changed security setting asks for a fresh one.
- [ ] **8 · New devices** · `backend/08-new-devices`
  Done when a second test browser waits for the right number, and a wrong number locks everything.

**Gate 1, without pages,** is a part of feature 8: every test of sign-in, lockout and the audit chain passes.

### Phase 2 · Vault and storage

- [ ] **9 · Vault keys** · `backend/09-vault-keys`
  Done when the database holds only wrapped (locked) keys, and the recovery key opens the vault.
- [ ] **10 · Folders** · `backend/10-folders`
  Done when "Important video" holds folders inside folders, and moving a folder into its own child is refused.
- [ ] **11a · Accounts on the disk** · `backend/11a-accounts`
  Done when test accounts on the disk show their space, health and label.
- [ ] **11b · Google Drive** · `backend/11b-google-drive`
  Done when a Google test account does the same.
- [ ] **11c · MEGA** · `backend/11c-mega`
  Done when a MEGA test account does the same.
- [ ] **12 · Uploads and downloads** · `backend/12-uploads`
  Done when a 2 GB file survives a stop in the middle and comes back with the same SHA-256.
- [ ] **13a · The three ways to add a file** · `backend/13a-three-ways`
  Done when every file still opens with any one account switched off, except a file whose backup is turned off, and no part lands on a side that was left out.
- [ ] **13b · Moves** · `backend/13b-moves`
  Done when a move that is stopped at any step goes on, and every file still opens.
- [ ] **13c · Labels** · `backend/13c-labels`
  Done when a new label or a removal moves the files first, and is refused when the storage pool would get too small.
- [ ] **14 · Streaming** · `backend/14-streaming`
  Done when the middle of a large video comes without loading the rest.

**Gate 2, without pages,** is a part of feature 14: a file still opens with any one account switched off, except a file whose backup is turned off.

### Phase 3 · Everyday features

- [ ] **15 · Recent, Starred, Recycle bin** · `backend/15-recent-starred-bin`
  Done when a restore works, and a burst of deletes stops and sends an alert.
- [ ] **16 · Shared links** · `backend/16-shared-links`
  Done when a second test browser opens a share without signing in, and no log shows its key.

**Gate 3, without pages,** is a part of feature 16: a shared link opens in a second test browser, and a restore from the bin works.

**Before the first link goes to another person,** or anybody else can reach Enclave: the country and Tor checks (D39, "Before anybody else can reach Enclave" in [`07-build-plan.md`](../spec/07-build-plan.md)).

### Phase 4 · Hardening

- [ ] **17 · Checks and repair** · `backend/17-checks-and-repair`
  Done when a piece that the owner damages by hand is made again. And when a test account is gone for good and repaired, every file still opens with any one other account switched off.

## What waits for round 2

The pages of every feature, and what can be tested only with a page or a phone:

| Feature | Waits |
| --- | --- |
| 7 | The owner's real passkey: fingerprint, phone or security key |
| 8 | The message on the phone, and the page with the three numbers. The phone needs HTTPS for that |
| 9 | The lock after some minutes, and in all tabs at once. How long the passphrase takes on the phone |
| 12 | Upload and download in the browser, also after a reload |
| 14 | The player and the previews |
| 16 | The page of the receiver. Only the browser knows the key after the `#` |

When the last box here is checked, write the plan of round 2: the screens, `frontend/NN-name`, in the same order. Then Gates 1 to 3 again, now with pages. Feature 18 and Gate 4 come last.
