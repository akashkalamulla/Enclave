# Feature 4 · Audit log: the plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax.

**Status:** approved by the owner on 2027-01-01, with all seven calls of section 8, one correction (call 6: blocked requests, in the spec and in the handover) and four additions: `record_event` refuses plain text also while the server runs (task 4), the detail `only_new_password` (task 5), signing out writes one entry also when two requests do it at once (task 5), and the commands for the second window work in PowerShell (task 7)
**Branch:** `backend/04-audit-log`, from `dev` (`8d47d97`)

**Goal:** Every security event of feature 3 leaves an entry that nobody can change unseen, and the owner can read the log and check it.

**Architecture:** What an entry is, and how its hash is calculated, knows no database and no web. One function, `record_event`, writes an entry in the transaction of the action, always as its last step. Two routes read the log and check it.

**Tech Stack:** nothing new. SHA-256 and JSON come with Python, the guard is a trigger of PostgreSQL 18.

**Spec:** D37 (made in task 1), D17, `docs/spec/02-security-model.md` §10, `04-backend.md` §2, §3.7 and §7, `06-ui-screens.md` (Activity), the rules in `docs/plans/backend.md`

## 1. What the owner decided (2027-01-01)

| | Decision |
| --- | --- |
| 1 | Entries stay forever. Nothing deletes or changes them, also not the server |
| 2 | The check finds a changed entry, a missing one in the middle, and missing ones at the end. So the newest number and hash also stand in a place of their own. The numbers have no gaps |
| 3 | The columns for IP, country and device exist now and belong to the hash, but stay empty. Feature 6 fills IP and country, feature 8 the device |
| 4 | No file names, folder names, email addresses, passwords, codes or tokens. A file is only its id. The page makes the names and groups like "Wrong password ×5" |
| Limit | Who controls the whole database can rewrite the whole chain. Only the signed weekly copy of feature 17 shows that |

Not in this feature: `GET /audit/export` and the signature (17), alerts (5).

## 2. The tables

**`audit_event`**, one row for each event. The server may read and add.

| Column | |
| --- | --- |
| `seq` | The number: 1, 2, 3, without a gap. Primary key. **Not** a `bigserial` |
| `format` | How the hash was calculated. Now always 1 |
| `at` | The clock of the database at the moment of writing, so the times stand in the order of the numbers |
| `kind`, `actor`, `result` | What, who, how it ended |
| `device`, `ip`, `country` | Empty for now |
| `details` | jsonb: only fixed words, whole numbers, yes or no, and ids |
| `prev_hash`, `hash` | 32 bytes each |

**`audit_head`**, exactly one row: the newest `seq` and its `hash`. The migration writes it with 0 and 32 zero bytes, so the first entry is no special case. The server may read it and change these two columns.

**The guard:** one trigger on `audit_event` refuses UPDATE, DELETE and TRUNCATE, for every role. The same one refuses DELETE and TRUNCATE on `audit_head`. Undoing the migration is refused as long as there is an entry.

**How an entry is written** (tried on 2027-01-01: 50 at once, 10 of them undone, no gap):

1. Lock the row of `audit_head`. The same command brings back the time and the details exactly as the database will give them back later.
2. Calculate the hash from that, and add the row with number + 1.
3. Write the new number and hash into `audit_head`. Until the request is saved, the next writer waits. When the request is undone, the number is free again.

**Format 1:** `SHA-256(prev_hash ‖ JSON)`. The JSON has these keys: `format`, `seq`, `at`, `kind`, `actor`, `result`, `device`, `ip`, `country`, `details`. UTF-8, keys sorted, no spaces. Empty columns are `null`. The time is UTC with six digits after the second, also when they are zeros: `2027-01-01T05:08:58.000000+00:00`.

## 3. The places of feature 3

| What happens | `kind` | `actor` | `result` | `details` |
| --- | --- | --- | --- | --- |
| The setup starts, or starts again | `setup_started` | `unknown` | `ok` | |
| The first code is confirmed | `authenticator_added` | `owner` | `ok` | |
| Signed in with the app | `signed_in` | `owner` | `allowed` | `method`, `only_new_password` |
| Signed in with a recovery code | `recovery_code_used` | `owner` | `allowed` | `codes_left`, `only_new_password` |
| A sign-in is refused | `sign_in_refused` | `unknown` | `failed` | `method`, `reason` |
| The third wrong code in a row | `tripwire_fired` | `unknown` | `blocked` | `method`, `reason` |
| A new password after the tripwire | `password_changed` | `owner` | `ok` | |
| Signed out | `signed_out` | `owner` | `ok` | |

- **`only_new_password`** is yes or no. Yes: the alarm was on, and this sign-in opened only "set a new password".
- **Signing out** writes one entry, also when two requests do it at the same moment. The one `UPDATE` that ends the session decides: only who really ended it writes the entry.
- **One request writes one entry.** So the third wrong code sends exactly the same commands as every other "no". Its entry has another word and not one more row.
- **I found a ninth place in the code:** a sign-in before the setup is finished (`_finished_owner` in `auth/sign_in.py`). It is refused too, so it gets a `sign_in_refused`.
- **Lock order:** `owner`, then `session`, then `audit_head`. After the entry, a request sends nothing more to the database. Every test of the server checks this by itself, so later features can't forget it.

## 4. The routes, both only for `SignedIn`

| Route | In | Out |
| --- | --- | --- |
| `GET /audit` | `before` (a number), `limit` (1 to 100, normally 50), `group` (`sign_ins`, `blocked`, `keys_settings`), `since` (a time) | `entries`, the newest first. `next_before`: the number for "Show older entries", or empty at the end. `total`: how many entries the log has |
| `POST /audit/verify` | | `ok`, `checked` (how many fit), `first_break_seq` (empty when all is fine) |

- The check reads the newest number first and goes up to it in parts of 1000, each with its own short connection. So a new entry in the meantime is no break, and the rest of the server goes on. Tried: 100,000 entries take 1.5 seconds, and one part holds up the server for at most 15 ms.
- `first_break_seq` is the first number from which the chain does not fit. Everything before it is good. What the check says:

| What somebody did | The number |
| --- | --- |
| Changed entry 5 | 5 |
| Removed entry 5 in the middle | 5 |
| Removed the newest entry, number 9 | 9 |
| Changed entry 5 **and** calculated its hash again | 6, because 6 still knows the old hash of 5. For the newest entry: its own number |
| Set `audit_head` back to 7, but left 8 and 9 | 8 |

## 5. Comparison with the approved screens

| On `Activity` and `PhoneActivity` | Where it comes from |
| --- | --- |
| "chain verified", "1,284 entries", **Verify again** | `POST /audit/verify`. The page knows itself when it asked ("checked 10:42") |
| Time, event, result, entry hash | `GET /audit`. The page turns `kind` and `details` into words, and shortens the hash |
| Tabs All, Sign-ins, Blocked, Keys & settings | `group`. "Blocked" is every entry with the result `blocked` |
| Tabs Sharing and Files | Features 16 and 12 add their groups |
| Today, last 7 days, last 30 days | `since`, calculated by the page, because only the page knows the owner's time zone |
| "Showing 11 of 1,284", **Show older entries** | `total` and `next_before` |
| "Wrong password ×5" | The page puts them together (decided) |
| Device & location | The columns are there and empty. Features 6 and 8 |
| "Filter by IP, device or file" | **Feature 6.** Until then there is nothing to search in |
| "Alerted", alert delivery | Feature 5 |
| Blocked per day, top sources, export, "emailed every week" | Features 6 and 17 |

## 6. How the owner tries it

`docker compose exec api python tests/try_it.py 4`, only in `enclave_test`, without a phone.

1. A made-up owner does the setup, signs in, is refused, and signs out. You see the entries: number, time, event, result, hash. The check says "chain verified".
2. The script tries to change, delete and empty the log: as the server, and with the strong key of the migrations. Each try is refused.
3. It switches the guard off and changes one entry. The check names exactly that one. It puts the old value back, and the check is fine again.
4. It removes the newest entry. The check notices that too.
5. **Now you:** the script makes a new log, prints commands for a second PowerShell window, beginning with `cd C:\Enclave`, and waits. Inside the SQL there are no double quotes, because PowerShell loses them. You change the entry that you like. Press Enter, and the check names your number.

## 7. The owner's piece

`first_broken` in `api/src/enclave/chain.py`: walk through the entries and give back the number of the first one that does not fit. About 6 lines. Before it, I explain how a hash chain works. The tests are there first.

```python
def first_broken(entries: Sequence[Entry], before: Link) -> int | None: ...
```

## 8. My calls, please check

1. **One request, one entry.** The third wrong code is one entry `tripwire_fired`, which also says why it was refused. A sign-in with a recovery code is one entry `recovery_code_used`, and not also a `signed_in`.
2. The word for somebody who is not signed in is `unknown`. It may also be the owner with a typing mistake.
3. A sign-in before the setup is finished also gets an entry.
4. The search field ("Filter by IP, device or file") comes with feature 6, when there is something to find.
5. Undoing the migration is refused while the log has an entry.
6. **Accepted until feature 6:** everybody who can reach the sign-in can make the log longer, and it stays forever. So feature 6 must write **one entry for each address in a period of time**, and not one for each request that it blocks. This is true for every reason: a locked address, a country, Tor. Every single try stays in `login_attempt`, where old rows can be deleted. The spec says something else today (`02-security-model.md` §6, picture and text), so task 1 corrects it.
7. If somebody changes an entry and also calculates its hash again, the check names the one after it.

## 9. Skills

| Skill | One thing that it changed |
| --- | --- |
| data-intensive-systems | The next number comes from a locked row, in the same transaction. So a request that is undone gives its number back. And the check reads the newest number and the last row in one command, so it never sees half of a new entry |
| software-design-philosophy | I compared two designs: PostgreSQL calculates the hash in a trigger, or the server does. The trigger is one command less, but then the rule for the hash stands in two languages. Now it has one place, `chain.py`. And `record_event` needs only the kind and the details: group and result belong to the kind |
| clean-architecture | `chain.py` knows no database, so you can write your piece, and a fixed example can test it. It stands outside `audit`, otherwise `auth` and `audit` would need each other |
| superpowers:writing-plans | The list "Review focus". It asked about a time with zero microseconds: Python then leaves the six digits out, and the hash would be another one |

## Global constraints

- `details` takes only fixed words (`StrEnum`), whole numbers, `bool` and `UUID`. A plain text is refused by the type check, and by `record_event` while the server runs. A `StrEnum` is also a `str`, so it asks for `StrEnum` and not for `str`.
- Nothing in the log or in an answer: email address, password, code, key, token.
- The server gets no UPDATE, DELETE or TRUNCATE on `audit_event`.
- Every refused sign-in: the same commands and the same number of hashes, also when the tripwire fires.
- An entry with an unknown format number counts as broken. It is never an error 500.
- Tests and `try_it.py 4` use only `enclave_test`. Only the tests may empty the log, and only there.

## Review focus

1. Writing the entry fails: then the action must not happen either. No session, no new password, and the browser gets no cookie (task 4).
2. A time with zero microseconds, a letter like `ü` in the details, a database with another time zone: the hash fits after reading it back (tasks 2 and 4).
3. New entries arrive while the check runs, or while somebody turns pages: no false alarm, nothing twice, nothing left out (task 6).
4. The break is exactly at the border of two parts, number 1000 or 1001 (task 6).
5. The row in `audit_head` is gone: the check says so, and no sign-in goes on without a log (tasks 4 and 6).

---

### Task 1: The decisions, and one Ctrl+C is enough

**Files:** `docs/spec/` 02 (§6 and §10), 04, 06, 07, 10, 12, `docs/handover.md`; `api/tests/try_it.py`, `api/tests/integration/test_try_it.py`

- [x] **Step 1:** D37 at the end of `10-decisions.md`: the decisions of section 1, the calls of section 8, the limit, and what it changes in D17. Correct the places that say something else (`bigserial`, the list of actors, `audit/` in the layout, "walks the chain"). In `handover.md`, delete the gap of feature 4. New gaps: **5** `alert_delivery` points to `seq`. **6** fills `ip` and `country`, adds the search, and writes one entry for each address in a period of time, for every reason to block. **8** fills `device`. **12 and 16** add the groups `files` and `sharing`. **17** the check names only the first break, so a broken log stays broken. Commit.
- [x] **Step 2: Test first.** In a real terminal (`pty`): start `try_it.py 3`, send one Ctrl+C while it waits for the password, and once more while it waits for the code. Each time: it ends within 3 seconds, says "Stopped", the exit code is 1, no traceback, and the terminal shows typed letters again. See it fail: today it needs two.
- [x] **Step 3:** `main()` sets its own handler for Ctrl+C before `asyncio.run`. See it pass, commit.

### Task 2: The chain

**Files:** `api/src/enclave/chain.py` (new), `api/tests/unit/test_chain.py`, `api/tests/examples/audit_format_1.json`

**Produces:** `Entry` (frozen dataclass with every column of `audit_event`), `Link(seq: int, hash: bytes)`, `START = Link(0, bytes(32))`, `hash_of(entry: Entry) -> bytes | None` (None: this format is not known), `first_broken(entries: Sequence[Entry], before: Link) -> int | None`

- [x] **Step 1: Tests first, the hash.** The fixed example, whose hash was calculated outside of our code (`sha256sum`). Each column changed once: another hash. Another order of the keys in `details`: the same hash. Zero microseconds. The same moment in another time zone: the same hash. Format 2: `None`.
- [x] **Step 2:** Write `Entry`, `Link` and `hash_of`, see them pass.
- [x] **Step 3: Tests first, the walk.** An empty part: `None`. Five good ones: `None`. Each row of the table in section 4 that needs no `audit_head`. An entry twice. Two entries in the wrong order. A part that begins at 1001. An unknown format: its number.
- [x] **Step 4: Explain** how a hash chain works. **The owner's piece:** leave `TODO(human)` with a hint in `first_broken`, and stop here.
- [x] **Step 5:** See them pass, commit.

### Task 3: The tables and the guard

**Files:** `api/alembic/versions/0003_audit_log.py`, `api/alembic/env.py`, `api/src/enclave/events.py` (new, here only the tables), `api/tests/database.py`, `api/tests/integration/test_audit_tables.py` (new), `test_migrations.py`

**Produces:** `AuditEvent`, `AuditHead`, `database.empty` that also empties the log

- [x] **Step 1: Tests first.** The two lines in `SERVER_MAY`. UPDATE, DELETE, TRUNCATE, MERGE and `ON CONFLICT DO UPDATE` on `audit_event`: refused for the server by its rights, and for the strong role by the guard. The server can't switch the guard off. DELETE and TRUNCATE on `audit_head`: refused. A second row in `audit_head`, the same number twice, a hash with 31 bytes: refused. Up, down and up again with an empty log. Down with one entry: refused, and the entry is still there.
- [x] **Step 2:** Write the migration, see them pass, commit.

### Task 4: Write an entry

**Files:** `api/src/enclave/events.py`, `api/tests/integration/test_events.py` (new), `conftest.py`

**Produces:** `Kind`, `Group`, `Result`, `Actor` (`StrEnum`), `async record_event(session: AsyncSession, kind: Kind, actor: Actor, **details: StrEnum | int | bool | UUID) -> None`

- [x] **Step 1: Tests first.** Three entries: numbers 1 to 3, the chain fits, `audit_head` is the third. An undone request in between leaves no gap. 50 at the same moment, 10 of them undone: 40 entries, no gap, the chain fits. What comes back from the database has the same hash, also with a database in another time zone. Every `Kind` has a group and a result. A plain text in the details is refused while the server runs, also inside a list, and so is a comma number: an error, and nothing is saved. A `StrEnum`, a number, yes or no and an id are fine. Without the row in `audit_head`: an error, and nothing is saved.
- [x] **Step 2: The rule "always last".** The fixture `app` watches every transaction: after the lock on `audit_head`, only commands for the log may follow. A test shows that it notices a wrong order.
- [x] **Step 3:** Write it, see them pass, commit.

### Task 5: The places of feature 3

**Files:** `auth/setup.py`, `auth/sign_in.py`, `auth/new_password.py`, `auth/sessions.py`, `api/tests/signing_in.py`, `api/tests/integration/test_audit_places.py` (new), `test_sign_in.py`

**Consumes:** `record_event`, `Kind`, `Actor`

- [x] **Step 1: Tests first, each place.** Every row of the table in section 3, and the ninth place, with exactly one entry and the right words. A refused sign-in keeps its entry, for each reason. `only_new_password` is no in a normal sign-in and yes after the tripwire, with the app and with a recovery code. A route that says `Denied` (wrong input, setup closed, the same password, no CSRF value) leaves none. When writing the entry breaks, for each place: an error 500, no cookie, and the database is as before.
- [x] **Step 2: Tests first, nobody can measure it.** `test_every_no_is_the_same_work` also counts the new commands, with the third wrong code in it.
- [x] **Step 3: Tests first, at the same moment.** Two requests sign out the same session: one entry. An old cookie that signs out again: no entry. 30 requests at once: right and wrong codes, recovery codes, signing out, a new password. All are done within 30 seconds, no error 500, no gap, the chain fits.
- [x] **Step 4: Nothing private.** After all places: the email address, both passwords, every code, the key and every cookie are nowhere in the two tables.
- [x] **Step 5:** Write it, see them pass, commit.

### Task 6: Read the log and check it

**Files:** `api/src/enclave/audit.py` (new), `main.py`, `api/openapi.json`, `api/tests/integration/test_audit.py` (new), `test_sessions.py` (`WHO_MAY`)

**Produces:** `GET /audit`, `POST /audit/verify`, `async check_log(sessions) -> Checked(checked: int, first_break: int | None)`

- [x] **Step 1: Tests first, the check.** An empty log and a good one. Every row of the table in section 4. The row in `audit_head` is gone: number 1. 2,500 entries with a break at 1000, at 1001 and at 2500. An entry that arrives while the check runs is no break.
- [x] **Step 2: Tests first, the pages.** Newest first. Page after page gives every number once, also when new entries arrive in between. The last page has no `next_before`. Each `group`, `since`, both together. `limit` 0 and 101, `before` 0, a time without a zone: 422. No answer has `prev_hash`.
- [x] **Step 3:** Write it, save the list of routes, see them pass, commit.

### Task 7: The owner tries it

**Files:** `api/tests/tries/audit.py` (new), `try_it.py`, `README.md`, `api/tests/integration/test_try_audit.py` (new)

- [x] **Step 1: Tests first.** With made-up hands: exit 0 twice in a row, and "WRONG" nowhere. With a check that always says "fine": the script says WRONG. Without a keyboard, step 5 is left out with a clear sentence. The printed commands have no double quote inside the SQL, and the first one is `cd C:\Enclave`. `enclave` is the same as before.
- [x] **Step 2:** Write the five steps of section 6, see them pass, run it in a real terminal, paste the printed commands into a real Windows PowerShell, commit.

### Task 8: Review, checks, note

- [ ] **Step 1:** `clean-code` as a review of the whole branch. Break every rule once on purpose, to see that a test notices it. Measure the time of each "no" again.
- [ ] **Step 2:** Every command under "All checks" ends with 0.
- [ ] **Step 3:** The note `docs/features/04-audit-log.md` with the part "Skills", the box in `docs/plans/backend.md`, commit.

The next steps have no box, because git and GitHub show them: push, green, merge into `dev`, green, the owner's test, the owner's yes, `production`.
