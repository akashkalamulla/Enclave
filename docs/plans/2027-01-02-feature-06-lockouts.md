# Feature 6 · Lockouts: the plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax.

**Status:** the owner said yes on 2027-01-02, with five small additions (13 to 17 in section 1), and one more after task 6 (18). They are worked in here
**Branch:** `backend/06-lockouts`, from `dev` (`23adb8b`)

**Goal:** Nobody can try passwords or codes for hours, and no stranger can fill the log, the mailbox, the memory or the disk. The owner always has a way in.

**Architecture:** A try is counted in PostgreSQL **before** its slow calculation. All rules are plain functions in one file that knows no database. What a stranger leaves behind goes through one function: it decides if the log gets an entry of its own, a joint one, or none, and it sends the same commands each time.

**Tech Stack:** Nothing new. PostgreSQL, FastAPI, Caddy and Vite as they are.

**Spec:** D39 (made in task 1), rule 4 in `docs/spec/00-README.md`, D36, D37, D38, `docs/spec/02-security-model.md` §2, §6, §9, §11, `04-backend.md` §2, §3, §5, §6, §11, `06-ui-screens.md` (sign-in, Security, Activity, Messages), the rules in `docs/plans/backend.md`

## 1. What the owner decided (2027-01-01 and 2027-01-02)

| | Decision |
| --- | --- |
| 1 | The country and Tor checks come later, together with the switch "private or public". No MaxMind account, no job `refresh_blocklists`, and `country` stays empty. They are a **must** before anybody else can reach Enclave, and before the first share link to another person. Until then, no page says "Only Sri Lanka allowed" or "Tor exits blocked" |
| 2 | Each new lock of an address makes one entry in the log. While an address is blocked, for whatever reason, its requests make at most one more entry in 24 hours. `login_attempt` counts every request |
| 3 | At most 20 addresses in 24 hours get entries of their own. From the next one on there is one joint entry: at once, and then at most one in an hour, with the number of addresses and of tries. Also for wrong tries, not only for blocked ones |
| 4 | Emails about locks are collected like wrong sign-ins: the first at once, then at most one in 15 minutes. No flood hides a try with the right password: it keeps its own entry and its own email, until the limit of point 5 is reached |
| 5 | **The limit for the whole account:** 10 wrong codes with the right password in 24 hours, from all addresses together. Then codes from the app are refused until the first of the ten is 24 hours old. So a thief has a chance of about 1 in 33,000 a day. A recovery code still works, and a new password sets the count back to 0. This alert has no switch and never waits, and it says all that |
| 6 | All these counts stand in PostgreSQL, not in Redis. Signing in works without Redis |
| 7 | 5 tries, then a lock of 15 minutes, 1 hour, 24 hours. The count is 0 again after a complete sign-in from this address, or after 24 hours without a wrong try |
| 8 | The numbers on the page ("3 attempts left", how long the lock lasts) are the same whatever was wrong |
| 9 | One try makes one entry, also when it fires the tripwire and locks the address. A lock is only for signing in: who is in goes on working, and can sign out |
| 10 | `PUT /security` and the ban list wait for feature 7, because they need a fresh passkey check |
| 11 | The server's role still may not delete anything. A function in the database deletes only what is old enough |
| 12 | (2027-01-02) **An email says from which address it came, with brackets:** `203[.]0[.]113[.]7`. So no mail program makes a link out of it |
| 13 | (2027-01-02) **One exception to rule 4 of `00-README.md`:** tries from addresses without a place in the log are counted in the same transaction, and the log gets one joint entry for them. Everything else keeps its entry in the same transaction |
| 14 | (2027-01-02) The email about a try with the right password, **while codes from the app are refused,** must not look like any wrong sign-in. It can be the owner with a right code. It says: the password was right, codes from the app are refused until (time), and a recovery code works |
| 15 | (2027-01-02) Old sessions go by `expires_at`, never by `revoked_at`. The server may change `revoked_at`, so with that one a taken-over server could delete the sessions of today (tried by the owner) |
| 16 | (2027-01-02) The owner's midnight is always a border between two rows of `login_attempt`. Otherwise the chart per day (feature 17) could never separate 23:50 and 00:10 again |
| 17 | (2027-01-02) Nobody cuts off a slow sender, and strangers can fill the line of the passwords. Nothing is built for that now. Both go into the handover, as a point before anybody else can reach Enclave |
| 18 | (2027-01-02, after task 6) **One call of `delete_old_rows()` takes at most 10,000 rows of each kind. So the nightly job calls it again, and each call is saved by itself, until it answers 0.** Otherwise the tables could still grow during an attack with very many addresses |

## 2. How it works

```mermaid
flowchart TD
  A["A try to sign in"] --> B{"1 · Count it.<br/>Is this address locked?"}
  B -->|"yes: no calculation"| L["423, and the time that is left"]
  B -->|"no"| C["2 · Calculate.<br/>One place in the line,<br/>no connection to the database"]
  C --> D{"3 · Decide.<br/>All three right, and<br/>the code is not used?"}
  D -->|"yes"| E["Signed in.<br/>Tries and locks are 0 again"]
  D -->|"no"| F["Count the wrong code for the account,<br/>leave the trace,<br/>answer how this address stands now"]
```

Step 1 and step 3 are two transactions. Between them no connection is held. If the server stops in the middle, the try stays counted.

**Tried on 2027-01-01 and 2027-01-02, in throw-away containers:**

| Tried | Result | So |
| --- | --- | --- |
| Caddy as it is today, with an address in `X-Forwarded-For` | It throws the address away. Every visitor is the gateway of Docker | Caddy must keep what the program in front of it says |
| Caddy that trusts `private_ranges` | The IPv6 addresses of Tailscale (`fd7a:115c:a1e0::/48`) are in there too. Again all devices were one | Only the IPv4 ranges that Docker uses are trusted |
| Caddy with these ranges, also with rubbish in the header | The server gets `DEVICE, GATEWAY`. Caddy passes rubbish on too | The server reads from the right side, and stops at the first address that is not ours |
| Tailscale Serve (its public source) | It writes the header new, for every request | A visitor can't bring an address along |
| 50 tries at once, counted after the calculation | 50 of 50 calculate | |
| The same, counted before it | Exactly 5 of 50, in 21 rounds | Count first |
| Delete with the server's role | Refused. Through the function, only old rows go. And no count is wrong when it runs in the middle of new tries | The function is the only way |
| 50 MB in one request, with and without its size | With our own small layer the server read about 120 KB, and its memory stayed the same. FastAPI has a limit too, but it answers with plain text, and our log would call it a bug | A layer of our own |
| The same, with `Connection: close` in the answer | Caddy sometimes made an error 502 out of it | We don't send that |
| 2 MB of headers, directly to the server | It takes them. Caddy stops at 1 MB, Vite at 16 KB | The server never gets an open port. `check_compose.py` watches that |

**Where the parts stand:**

| File in `api/src/enclave/` | What only it knows |
| --- | --- |
| `ip.py` | Who may tell us the address of a visitor, and the form in which it counts. No database |
| `body_limit.py` | How long a request may be. No database |
| `auth/limits.py` | **Every rule of D39 as plain functions:** tries, locks, the limit for the account, the places in the log. No database, no web |
| `auth/tries.py` | Counts the tries of an address, before the calculation (table `ip_lockout`) |
| `auth/traces.py` (today `attempts.py`) | What a try leaves behind (tables `login_attempt`, `logged_ip`, `joint_entry`) |

## 3. The tables (migration `0005_lockouts.py`)

| Table | Columns | The server and the worker may |
| --- | --- | --- |
| `ip_lockout` (new) | `ip` (key), `tries` (since the last lock), `locks` (so many in a row), `last_try_at`, `locked_until` | read, add, change all but the key |
| `logged_ip` (new) | What the log has already said about an address: `ip` (key), `own_entry_at`, `blocked_entry_at`, `joint_at` (last counted for the joint entry), `seen_at` | read, add, change all but the key |
| `joint_entry` (new, exactly one row) | `told_at`, `addresses`, `tries`: how many are not told yet | read, change |
| `login_attempt` (new form) | `id`, `starts_at`, `ip` (empty: the joint row), `method`, `result`, `reason`, `tries`. One row for each **quarter of an hour,** address and kind of try, and its number grows | read, add, change only `tries` |
| `session` | new: `ip` | add it |
| `owner` | new: `wrong_code_times`, at most 10 times | as before |

- **Why a quarter of an hour?** All time zones of today differ from world time by whole quarters: Colombo by 5:30, Nepal by 5:45. So every midnight is a border, in every time zone. And the server needs no new setting, also when the owner moves to another zone.
- **Old rows of `login_attempt`** are put together in the same way. None gets lost.
- **`delete_old_rows()`**, a function in the database. It runs with the rights of the role that owns the tables (`SECURITY DEFINER`), takes no arguments, has a fixed search path, and only the server's role may call it. It deletes: rows of `login_attempt` after **90 days**, sessions **90 days after their `expires_at`**, and rows of `ip_lockout` and `logged_ip` after **2 days**. Nothing in these two counts longer than 24 hours. It looks at `expires_at`, because the server's role can't change that one, and a session ends at most 12 hours after its start.
- **How much can a stranger fill?** `login_attempt`: at most about 8,000 small rows a day, whatever happens. Without an attack, a handful. `ip_lockout` and `logged_ip`: one row for each address that really got a calculation, so only as fast as the server calculates, and for 2 days.

## 4. Who is asking?

```
your phone -> Tailscale Serve -> Docker's gateway -> Caddy -> server
              writes the address   172.x.0.1          keeps it, and adds the gateway
```

- **Who may tell the server the address?** Only Caddy, and while building Vite. And to Caddy only what stands directly in front of it: Docker's gateway, where Tailscale Serve comes in. Nobody else can reach these ports, because they are open only inside this PC.
- **The server begins with who is really connected to it, and goes back step by step.** As long as an address is one of ours (`127.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`: this PC and Docker), it believes what this one says about the one before. The first address that is not ours is the visitor. Who stands there can't add anything that we believe.
- Something unreadable in the header ends the walk. Nobody gets a new address by sending rubbish.
- If all of them are ours, it is **the PC where Enclave runs,** and it counts as `127.0.0.1`.
- **The form that counts,** everywhere the same (locks, sessions, log, search): an IPv4 address by itself. From IPv6 the whole network (`2001:db8:1:2::/64`), because one visitor owns all of it. But in `fd7a:115c:a1e0::/48`, the network of Tailscale, each address by itself.
- Caddy trusts the same three ranges, and Vite sends the header too (`xfwd`). uvicorn has its own idea of this header, so it is switched off: one place decides. A test of the real build sends two addresses through Caddy and sees two counts.

## 5. Counting, and what the page hears

1. **Before the calculation,** one short transaction takes the row of this address. Is it locked? Then 423, without a calculation. Otherwise the try counts, and the request gets its place in the line of the passwords. **The fifth try sets the lock at once.** If the line is full, all of this is undone: `503 busy` never costs a try.
2. **After it:** a complete sign-in sets tries and locks back to 0, also the lock that this try has just set. After a "no" it stays as it is.
3. **One request has one place in the line,** for all its calculations and until it is decided. At most 4 tries are counted at the same moment. They are decided one after the other, because each of them changes the row of the owner and the log. All others wait in the memory of the server, without one of its 10 connections to the database. So a flood leaves connections for who is signed in. At most 100 requests wait to be counted, and at most 50 of one address. The next one hears `503 busy`.

| Answer | Body |
| --- | --- |
| `GET /auth/tries`, before the first try | `{"tries_left": 5, "lock_seconds": 900}` |
| 401, a wrong try | `{"code": "wrong_sign_in", "tries_left": 3, "lock_seconds": 900}` |
| 423, locked. Also the fifth wrong try itself | `{"code": "locked", "tries_left": 0, "lock_seconds": 872}` and `Retry-After` |
| 413, longer than 64 KB | `{"code": "too_large"}` |

- `lock_seconds` is how long the lock lasts: the one that comes next, or with `tries_left: 0` the rest of this one. Both numbers depend only on the address and on how often it tried.
- **`POST /setup`** counts like a wrong try, because nobody has shown yet that they are the owner. The finished setup sets it back to 0.
- After a lock of 24 hours everything is 0 again. So one address has about 15 tries a day.
- A request while the address is locked is no wrong try. It makes no lock longer.

**The limit for the whole account** stands in `owner`, and every sign-in waits for the row of the owner. So the count is always right.

- Each wrong or used code with the right password writes down its time, also a recovery code. With 10 times that are younger than 24 hours, **codes from the app are not even looked at.** A right one is not used up.
- As long as it is closed, nothing makes it longer. A refused code still counts for the address and for the tripwire. So the brake of D38 works then too.
- The answer is the same 401 or 423, after the same work. Only the trace has the reason `app_codes_closed`.

## 6. What the log and the mailbox get

One function, `leave_trace`, writes down everything that somebody who is not signed in does. It always sends the same commands. The conditions stand inside them.

| What happened | Entry | Email |
| --- | --- | --- |
| A wrong try | `sign_in_refused` | As today (D38) |
| The right password with a wrong code, before the limit | `sign_in_refused`, **always its own** | As today. It never waits for the others |
| The same, after the limit | Like a wrong password: its own if the address has a place, otherwise the joint one | It can share one with wrong passwords. **But it always says what it was** (below) |
| The fifth try | `address_locked`, in place of `sign_in_refused` | Collected with the locks. If the password was right, with those |
| A request while the address is locked | `address_blocked`, one in 24 hours | Collected with the locks (D38: a block has the same switch) |
| The third wrong code in a row | `tripwire_fired`, always its own | At once |
| The tenth wrong code in 24 hours | `app_codes_closed`, always its own | At once, without a switch |
| A start of the setup | `setup_started` | Never |
| **From an address that has no place in the log** | `many_addresses`: at once, then one an hour, with `addresses` and `tries` | One for each entry |

- **One try, one entry.** When two things happen at once, the first of this list counts: tripwire, limit, lock, wrong try. The other ones stand in its details (`locked_minutes`, `closed_minutes`).
- **The 20 places.** An address keeps its place until its last own entry is 24 hours old. So in any 24 hours, never more than 20 addresses have entries. A try with the right password needs no place and takes none.
- **The rest must not get lost.** When no further request comes, nobody would write the last joint entry. So the worker looks every 5 minutes.
- At the very most, strangers make about 360 entries a day.
- Every entry gets `ip`. Only what Enclave does itself, and the joint entry, have none. `country` stays empty.

**The new emails.** Every email about something that came from outside gets a line **From:** with the address in brackets. Several addresses: how many. Our own: "the PC where Enclave runs". Entries from before this feature have no address, and then no such line.

| Kind | Subject | What it says | What to do |
| --- | --- | --- | --- |
| `address_locked` | An address is locked | Five tries from one address were wrong. Nobody can sign in from there for 15 minutes | Nobody got in with that. Every other address works. If it was you: wait, or take another device |
| `address_blocked` | A locked address tried again | It was not even looked at | The same |
| several of both | Addresses were locked 4 times | How often, from how many addresses | The same |
| `sign_in_refused` or `address_locked` with the right password | Your right password, with a wrong code | As today. And when it locked the address: for how long | **Your password** |
| `sign_in_refused` or `address_locked`, while codes from the app are refused | Your right password, but codes from the app are refused | The password was right. Until (time) Enclave refuses every code from the app, **also the right ones.** So nobody knows if this one was right | **If that was you: a recovery code works.** Then **Your password** |
| the same, in one email with wrong passwords | 12 wrong sign-ins, 2 of them with your right password | How often the password was wrong, and how often it was right. Then the same | The same |
| `app_codes_closed` | Codes from your app are refused | Your right password came with a wrong code 10 times in 24 hours. Until (time) Enclave refuses every code from the app, **also the right ones** | **A recovery code works.** Sign in with it, and choose a new password. After that, the codes from the app work again |
| `many_addresses` | Very many addresses try to sign in | More than 20 in 24 hours. In this message: 179 addresses with 712 tries | Nobody got in with that. You have to do nothing. Your log has one joint entry an hour for them |

- **The advice "Your password" learns two things.** While codes from the app are refused, it says "with a recovery code" and until when. And the brake says: *If the page says that this device is locked, take another one, or wait until the time is over.*
- An email that comes a day late does not say "refused until yesterday". It says that the codes work again.
- Who changed the log could have written anything into `ip`, also an address of a web page. So the email shows it only after it was read as an address once more.

## 7. Two timed jobs in the worker

| Job | When | What |
| --- | --- | --- |
| `write_joint_entry` | Every 5 minutes | Writes the joint entry if something is not told yet and the last one is an hour old |
| `delete_old_rows` | Every night at 4:00. If the PC sleeps then, when it is back | Calls the function of section 3 again and again, until it answers 0. Each call is a transaction of its own, so what is deleted stays deleted, also when the worker stops in the middle |

## 8. The routes

| Route | Who | What |
| --- | --- | --- |
| `GET /auth/tries` (new) | everybody | `tries_left` and `lock_seconds` of the own address |
| `POST /auth/password`, `POST /auth/recovery-code`, `POST /setup` | everybody | new: 423, and the two numbers in 401 |
| `GET /security` (new) | `SignedIn` | `recovery_codes_left`, `tries_until_lock` (5), `lock_seconds` (`[900, 3600, 86400]`). Only what is true today |
| `GET /sessions` | `SignedIn` | new in each: `ip` |
| `GET /audit?ip=` | `SignedIn` | only the entries of this address. It takes an address, or the form in the log |
| every route | | 413 above 64 KB, also when the request does not say its size |

Not in this feature: `PUT /security`, `ip_ban` and its routes (7), countries and Tor (before anybody else can reach Enclave), search by device (8) and by file (12), `GET /activity/summary` (17).

## 9. Comparison with the approved screens

| On the screen | Where it comes from |
| --- | --- |
| `SignIn`: "5 attempts left, then this IP is locked out for 15 min", before the first try | `GET /auth/tries` |
| `SignInWrong`: "3 attempts left …" | 401 with the two numbers |
| `SignInLocked`: the time left. `Messages`: "Try again in 14:32" | 423 with `lock_seconds`. After a reload, `GET /auth/tries` |
| `SignIn`, side panel: "5 tries / 15 min per IP" | True now |
| `SignIn`, side panel: "Only Sri Lanka allowed · Tor exits blocked". `SetupFinish`: allowed countries. `Security`: the same two, also in the score | **Must not be shown** before these checks exist. Goes into `06-ui-screens.md` |
| `Security`: "8 of 10 left" | `GET /security` |
| `Security`: "Lock out an IP after 5 failed tries (15 min, then 1 h, then 24 h)" | `GET /security` |
| `Security`: what is always on | One line more: after 10 wrong codes in 24 hours, codes from the app are refused |
| `Security`: signed-in devices with their IP | `GET /sessions` |
| `Security`: **Ban IP**, the ban list, all switches of the strict rules | Feature 7 |
| `Activity`: tab "Blocked" | The new kinds `address_locked`, `address_blocked` and `app_codes_closed` have this result |
| `Activity`: the location of an entry | `ip`. The country stays empty |
| `Activity`: the chart and the top sources. `AllFiles`: the banner "Blocked 5 sign-in attempts" | Feature 17 makes the routes. The numbers stand in `login_attempt` from now on |

## 10. How the owner tries it

`docker compose exec api python tests/try_it.py 6`, only in `enclave_test`, with its own small server and its own worker. Instead of waiting, the script makes rows older.

1. **Five wrong passwords from one address.** I see 4, 3, 2, 1 left, then "locked" and the time. The email comes: **you read it at `http://localhost:8025`.** From another address I sign in at the same moment.
2. **Fifty tries at once** from one address. The script counts the calculations: at most five.
3. **Ten wrong codes with the right password,** from many addresses. Then a right code from the app gets exactly the same "no", and the email says why. A recovery code works. After the new password, the app works again.
4. **The brake:** three wrong codes on purpose and then a right one, from one device. I get in, and must choose a new password.
5. **200 addresses at once,** and in the middle one try with the right password. The log has entries of 20 addresses, one joint entry, and the one with the right password. Its email comes at once. One hour later: one more joint entry, with the rest.
6. **50 MB in one request.** It is refused, and the script says how much the server took of it.
7. **A row in `login_attempt` that is 91 days old** is gone after the nightly job. One of 89 days is still there, and so is every entry in the log.
8. At the end: your own `enclave` is the same as before.

## 11. The owner's piece

`next_lock` in `api/src/enclave/auth/limits.py`, about 3 lines. Before it, I explain in simple words why a try is counted before the calculation, and why the page never says what was wrong. The tests are there first.

```python
def next_lock(locks_before: int) -> timedelta:
    """How long the next lock of an address lasts. `locks_before`: so often it was locked already."""
```

## 12. Smaller calls, if the owner says yes

1. **The fifth wrong try itself hears "locked".** Otherwise the page would say "0 attempts left", and nobody knows what that means.
2. **A start of the setup counts like a wrong try.** So after five starts you wait 15 minutes. Otherwise everybody could let the server calculate without end, until the setup is finished.
3. **Wrong recovery codes count to the ten too,** as they do for the tripwire (D36). One rule is easier to remember.
4. **The sign-in that only opens "choose a new password"** counts as a complete one. All three were right.
5. **The longest request is 64 KB for every route.** The spec says 8 MB, but nothing needs that before feature 12. The pieces of a file then get a larger limit of their own.
6. **Sessions stay 90 days** after their end, like `login_attempt`.
7. **`127.0.0.1` in the log means the PC where Enclave runs.** Docker's own addresses change with each new network, and they would tell nobody anything.
8. **The building copy locks you out too.** The README gets the command that ends such a lock there.

**Known limits:**

- A program on the PC itself can name any address. It gets around the limit for one address, but never around the limit for the whole account.
- Devices behind the same IPv4 address count as one, for example in a mobile network. A device in Tailscale has two addresses, so it has twice five tries.
- A thief with the right password can keep the app codes closed, by trying again each time. A recovery code and a new password end that.
- Very many addresses can still fill the line of the passwords. Then the owner gets `503 busy` for a while, too.
- After a wrong try, somebody else behind the same address can see that it happened (`GET /auth/tries`), but nothing more.

## 13. Skills

| Skill | One thing that it changed |
| --- | --- |
| superpowers:brainstorming | It asks for what the pictures need before how it is built. The sign-in page shows "5 attempts left" **before** the first try, so it needs a route that nobody had named: `GET /auth/tries` |
| software-design-philosophy | I compared two designs: each route decides itself what the log gets, or one function does it. With the first one, the rules about places, joint entries and equal work would stand in five places. And the place in the line is taken inside the transaction that counts, so "take the try back when the line is full" is no case of its own |
| clean-architecture | All rules stand in `limits.py`, without a database. So the owner can write `next_lock`, and a test can go through 24 hours in a millisecond. And only `ip.py` decides who may name an address: uvicorn's own way is switched off |
| data-intensive-systems | Two commands, "read how often" and "write one more", would let 50 tries through. One command locks and reads the row, also when it is new. All rows are locked in one fixed order, so two tries never wait for each other for ever. And the 20 places are counted in a command of their own **after** the lock: in the same one, PostgreSQL would still see the old number |
| production-readiness | Every table that a stranger can fill has an end and a job that empties it. And a flood from one locked address would take all 10 connections, so that nobody who is signed in could work: now at most 4 are counted at the same moment, and one is decided |
| superpowers:writing-plans | The list "Review focus". It asked what happens when the clock of the PC was wrong: a lock would have lasted a year |

## Global constraints

- **Every "no" of a sign-in:** the same commands in the same order, and the same number of calculations. Whatever was wrong, with an entry of its own, a joint one or none, and also when the tripwire fires, the address gets locked or the codes close.
- **Rows are locked in this order:** `owner`, `session`, `ip_lockout`, `logged_ip`, `joint_entry`, `login_attempt`, `audit_head`. `record_event` stays the last step.
- No connection to the database is held during a calculation.
- The numbers that the page gets depend only on the address.
- The server's role can't delete a row anywhere.
- No address of a visitor in the logs of the programs. Only in the database, and in the emails with brackets.
- Signing in asks nothing from Redis.
- A time in the database that lies further ahead than it can be counts as over (`waits.is_ahead`).
- **The tests of the audit log stay as strict as they are.**
- Tests and `try_it.py 6` use only `enclave_test` and number 1 in Redis.

## Review focus

1. The clock of the PC was wrong, and a lock, a wrong code or a place in the log lies a year ahead: nobody is locked out for a year (tasks 6 and 11).
2. The server breaks in the middle of a try, or the browser goes away: the try stays counted, and its place in the line is free again (task 9).
3. `X-Forwarded-For` twice, empty, with rubbish, with an IPv4 address inside an IPv6 one, or not at all (task 2).
4. The owner signs in while a fifth wrong try from the same address is still calculated: no entry about a lock that is not there (task 11).
5. A request that is exactly as long as allowed, and one that says a smaller size than it has (task 3).
6. An email about the limit arrives a day late, or after the new password (task 7).

---

### Task 1: The decisions

**Files:** `docs/spec/` 00 to 12, `CLAUDE.md`, `docs/handover.md`

- [x] **Step 1: Rule 4.** The exception of D39 stands in rule 4 of `00-README.md` itself. The same rule in `CLAUDE.md` and in `09-agent-instructions.md` (twice) says it too.
- [x] **Step 2:** D39 at the end of `10-decisions.md`: sections 1 and 12, what it replaces in D3, D36, D37 and D38, and the limits. Then correct every place that says something else. Known so far: 01 (what is there, lines about countries, Tor and the alerts), 02 §2, §6 (403 for every block becomes 423 for a lock, and no Redis), §9, §11, 03 (Redis, the picture of the sign-in), 04 §1, §2, §3.1, §3.7, §3.9, §5, §6, §8, §11, 05 (423), 06 (section 9 of this plan), 07 (features 3, 6, 7, 16, 18), 08 (secrets, Redis), 09, 11 (Q18), 12. Then search once more for `lockout`, `Redis`, `403`, `country`, `Tor`, `MaxMind`, `login_attempt`, `8 MiB`.
- [x] **Step 3:** `handover.md`: delete the question and the open point of feature 6. New:
  - **Before anybody else can reach Enclave, and before the first share link to another person:** the country and Tor checks with the switch "private or public". As a must also in the build plan, at features 16 and 18. Two more points stand there, and nothing is built for them now: **strangers can fill the line of the passwords,** and then the owner hears "busy" for a while. And **nobody cuts off a slow sender:** 300 requests that never finished were all still open through Caddy after 80 seconds. It did no harm (tried on 2027-01-02).
  - **The screens:** no page promises these checks before they exist. `127.0.0.1` means the PC itself. Before the first try, the sign-in page asks `GET /auth/tries`.
  - **7:** `PUT /security`, `ip_ban` and its routes. A ban blocks for `leave_trace` like a lock. A wrong passkey counts as a try, through `counted_try`.
  - **8 and 12:** search by device and by file. **12:** the limit for the pieces.
  - **18:** when something else than Tailscale Serve stands in front of Caddy, the trusted ranges in `ip.py` and in the `Caddyfile` must be exactly that one. And room for about 300 emails a day: three kinds are collected now, at most 96 of each.
- [x] **Step 4:** Commit.

### Task 2: Who is asking?

**Files:** `api/src/enclave/ip.py` (new), `Caddyfile`, `web/vite.config.ts`, `api/Dockerfile`, `docker/check_compose.py`, `docker/test_check_compose.py`, `api/tests/browser.py`, `api/tests/tries/server.py`, `api/tests/unit/test_ip.py` (new)

**Produces:** `THIS_PC = "127.0.0.1"`; `counted_ip(text: str) -> str | None` (empty: this is no address); `ip_of(peer: str | None, forwarded: Sequence[str]) -> str`; `VisitorIp = Annotated[str, Depends(...)]`; `Browser(server, ip: str | None = None)`, without one each browser gets its own from `198.18.0.0/15`

- [x] **Step 1: Tests first, the walk.** `ip_of("172.18.0.5", ["100.101.102.103, 172.18.0.1"])` is the phone. A visitor that is connected directly and sends the header: only the connection counts. `"6.6.6.6, 203.0.113.7, 172.18.0.1"`: `203.0.113.7`, never `6.6.6.6`. Only ours, no header, an empty one, rubbish before the gateway: `THIS_PC`. Two header lines count as one. `::ffff:172.18.0.1` is ours.
- [x] **Step 2: Tests first, the form.** `2001:db8:1:2:3:4:5:6` and `2001:db8:1:2::9` are the same `2001:db8:1:2::/64`. Two addresses in `fd7a:115c:a1e0::/48` are two. `::ffff:203.0.113.7` is `203.0.113.7`. `"203.0.113.7:80"`, `"abc"` and `""` are none.
- [x] **Step 3: Tests first, the rule.** `check_compose.py` complains when `api` has an open port.
- [x] **Step 4:** Write it. Caddy trusts the three ranges, Vite gets `xfwd`, uvicorn `--no-proxy-headers`. Commit. If the whole way is right, task 5 shows by hand, and task 9 with the robot browser.

### Task 3: The longest size of a request

**Files:** `api/src/enclave/body_limit.py` (new), `main.py`, the routes that take a body, `api/openapi.json`, `api/tests/unit/test_body_limit.py` (new)

**Produces:** `BodyLimit` (a layer inside `AnswerMiddleware`), `MOST_BYTES = 64 * 1024`, 413 `too_large`

- [x] **Step 1: Tests first.** Exactly 65,536 bytes get in, one more is 413, both with and without a stated size. A size of 10 and a body of 1 MB: 413. A stated size of 50 MB: refused before the first byte is read. Without a stated size, the app never asks for more after the limit. Every route, also one that does not exist and one without a body: no error 500. The answer has our headers and our shape, and our log has no bug.
- [x] **Step 2:** Write it, see them pass, commit.

### Task 4: The tables, and the function that deletes

**Files:** `api/alembic/versions/0005_lockouts.py` (new), `api/alembic/env.py`, `api/src/enclave/auth/tries.py` (new, only its table), `auth/traces.py` (from `attempts.py`), `auth/sessions.py`, `owner.py`, `api/tests/database.py`, `test_migrations.py`, `test_sign_in_tables.py`

**Consumes:** `VisitorIp`
**Produces:** the tables of section 3; the function `delete_old_rows()`; `count_attempt(session: AsyncSession, ip: str | None, method: AuthMethod, result: str, reason: StrEnum | None) -> None` (one more in the row of this quarter of an hour)

- [x] **Step 1: Tests first, the rights.** `SERVER_MAY` with section 3. With the server's role: `DELETE` on each table is refused, and so is a change of anything but `tries` in `login_attempt`. `delete_old_rows()` works for it, and not for any other role.
- [x] **Step 2: Tests first, what goes.** 91 days and 89 days, for `login_attempt` and for sessions. 3 days and 1 day for the two others. **With the server's role:** it sets `revoked_at` of a session of today back by 100 days and calls the function. The session is still there. A row that somebody holds right now is left for the next night. The log stays as it is.
- [x] **Step 3: Tests first, the migration.** Three old rows of the same quarter of an hour and kind become one with `tries` 3. Going back and forward again works.
- [x] **Step 4: Tests first, counting.** The same try twice in a quarter of an hour: one row, 2. Another address, another quarter, another reason: a new row. A try at 23:50 and one at 00:10 in Colombo: two rows, each on its own day. For every time zone that Python knows, each midnight of the next year is a border. The joint row without an address is one row too.
- [x] **Step 5:** Write it. All tests of signing in pass with the new form. Commit.

### Task 5: The address in the log, in the sessions and in the search

**Files:** `events.py`, `auth/sessions.py`, `auth/setup.py`, `auth/sign_in.py`, `auth/new_password.py`, `alerts/routes.py`, `jobs.py`, `audit.py`, `auth/security.py` (new), `main.py`, `api/openapi.json`, `api/tests/browser.py`, `test_events.py`, `test_sessions.py`, `test_audit.py`, `test_security.py` (new)

**Consumes:** `VisitorIp`, `counted_ip`
**Produces:** `record_event(session, kind, actor, ip: str | None, **details)`; `Visitor.ip`; `start_session(session, response, method, ip)`; `GET /security`

- [x] **Step 1: Tests first.** Every entry that comes from a request has the address of its browser, and the check of the log still says good. An entry of the worker has none. The list of sessions shows two browsers with two addresses.
- [x] **Step 2: Tests first, the search.** By an IPv4 address, by any address of an IPv6 network, by the form in the log. Together with a tab and a time. Nonsense is 422, and the answer does not repeat it.
- [x] **Step 3: Tests first, `GET /security`.** 10 left, and 9 after a recovery code. Only for `SignedIn`. No word about countries or Tor.
- [x] **Step 4:** Write it, save `openapi.json`.
- [x] **Step 5:** By hand, in both builds, through the open port of the PC: start the setup with a made-up `X-Forwarded-For`, and look which address the log has. Also without one, and with rubbish. Commit.

### Task 6: The rules

**Files:** `api/src/enclave/auth/limits.py` (new), `api/tests/unit/test_limits.py` (new)

**Consumes:** `waits.is_ahead`
**Produces:** `TRIES = 5`; `LOCKS` (15 minutes, 1 hour, 24 hours); `FORGOTTEN_AFTER` (24 hours); `Standing(tries: int, locks: int, last_try_at: datetime | None, locked_until: datetime | None)`; `next_lock(locks_before: int) -> timedelta`; `is_locked(standing, now) -> bool`; `one_more(standing, now) -> Standing`; `numbers_for_the_page(standing, now) -> TriesLeft(tries_left: int, lock_seconds: int)`; `MOST_WRONG_CODES = 10`; `codes_closed_until(times: Sequence[datetime], now) -> datetime | None`; `one_more_wrong_code(times, now) -> list[datetime]`

- [x] **Step 1: Tests first.** One address through two days, without a database: 4, 3, 2, 1 left, lock of 15 minutes, 5 left, lock of 1 hour, lock of 24 hours, and then 15 minutes again. Four tries, 23 hours and 59 minutes: the fifth locks. 24 hours: 4 left. 1 second left is 1, never 0.
- [x] **Step 2: Tests first, the account.** Nine times in 24 hours: open. Ten: closed until the first is 24 hours old, to the second. Then one more wrong one closes it again. While it is closed, nothing is added.
- [x] **Step 3: Tests first, the wrong clock.** A lock, a last try and ten wrong codes that lie a year ahead count as over.
- [x] **Step 4:** Write everything but `next_lock`. **The owner's piece: explain, leave `TODO(human)` with a hint, and stop.** Then commit.

### Task 7: The new kinds and their emails

**Files:** `events.py`, `alerts/letters.py`, `alerts/due.py`, `alerts/sending.py`, `test_letters.py`, `test_due_letters.py`, `test_sending.py`, `test_alert_saving.py`

**Consumes:** `codes_closed_until`, `Owner.wrong_code_times`, `THIS_PC`
**Produces:** `Kind`: `ADDRESS_LOCKED`, `ADDRESS_BLOCKED`, `APP_CODES_CLOSED` (result blocked), `MANY_ADDRESSES` (result failed), all in the group `sign_ins`; the switch `sign_in_failed`, only `APP_CODES_CLOSED` always; `Told.ip: str | None`; `Moment.app_codes_closed_until: datetime | None`; `Collected.LOCKS`

- [x] **Step 1: Tests first, what they say.** The whole text of these: an address is locked, five locks and a blocked one in one email, the codes from the app are refused, very many addresses. **And a try with the right password while codes from the app are refused:** alone, twice, in one email with ten wrong passwords, and when it locked the address. Each of these four says that the password was right, until when codes are refused, and that a recovery code works. The line "From" with one address, with three, with the PC itself, with an IPv6 network, and with something in the log that is no address: that is never shown. In every email at every moment: nothing that turns into a link.
- [x] **Step 2: Tests first, the moment.** Codes closed and a new password needed: "sign in now, with a recovery code". Codes closed without the tripwire: the brake with a recovery code. Codes open again, or the password changed: no "refused until". The brake names the locked device.
- [x] **Step 3: Tests first, who waits for whom.** A lock does not wait for wrong passwords, and two locks share the 15 minutes. A lock that came with the right password goes with these. `app_codes_closed` waits for nothing, and goes out right after the tripwire, before everything else.
- [x] **Step 4:** Write it, see them pass, commit.

### Task 8: One request, one place in the line

**Files:** `auth/passwords.py`, `auth/recovery.py`, `auth/setup.py`, `auth/new_password.py`, `auth/sign_in.py`, `test_passwords.py`

**Produces:** `Passwords.take_place() -> Place` (`Busy` when the line is full); `Place` with `hash`, `fits`, `hash_like` and `leave()`, also as `with passwords.take_place() as place:`

- [x] **Step 1: Tests first.** 22 places, the 23rd is `Busy`. The ten hashes of the recovery codes take one place, not ten, and nobody can push in between them. After an error, and after a browser that goes away, the place is free. Never more than 2 calculations at work.
- [x] **Step 2:** Write it. Nothing else changes: all tests of signing in pass as they are. Commit.

### Task 9: Counting before the calculation

**Files:** `auth/tries.py`, `auth/sign_in.py`, `auth/setup.py`, `errors.py`, `api/openapi.json`, `test_tries.py` (new), `test_sign_in.py`, `test_recovery_codes.py`, `test_setup.py`, `signing_in.py`, `web/e2e/visitor-address.spec.ts` (new), `README.md`

**Consumes:** `limits.py`, `VisitorIp`, `count_attempt`, `Passwords.take_place`
**Produces:** `CountedTry(place: Place, standing: Standing)`, how the address stands with this try; `counted_try(parts: Parts, ip: str, method: AuthMethod) -> AsyncContextManager[CountedTry]` (423 when locked, `Busy` when the line is full); `forget_tries(session, ip)`; `standing_of(session, ip)`; `GET /auth/tries`

- [x] **Step 1: Tests first, the count.** 50 at once from one address: 5 calculations, 50 times 423. Five wrong ones, one after the other: the numbers of section 5. Another address is free at the same moment. A right fifth try gets in, and the count is 0. After the lock is over: 5 left, and the next lock is 1 hour. A 422 and a 503 cost nothing.
- [x] **Step 2: Tests first, nobody learns anything.** For each `Mistake`, with both kinds of codes, and when the tripwire fires: the same status, the same body, the same header. A locked address gets the same 423 for a right password.
- [x] **Step 3: Tests first, who is in stays in.** From a locked address: the list of sessions, and signing out, work. And while 30 requests wait for the row of one address, somebody who is signed in gets an answer. The 51st of one address hears `503`, and another address still gets in.
- [x] **Step 4: Tests first, when it breaks.** An error in the calculation, a database that fails at the end, a browser that goes away: the try is counted, and the line is as empty as before.
- [x] **Step 5: Tests first, the setup.** Five starts from one address, then 423, from another address not. The finished setup sets it back. `409 setup_closed` costs no try.
- [x] **Step 6:** Write it. The robot test: five wrong tries from one address through the real Caddy, then 423, and 5 left for the other one. The README gets the command that ends a lock in the building copy. Commit.
- [x] **Step 7, found while trying task 13:** counting had its limit, but at the end each try waited for the row of the owner and kept a connection. So a flood from 200 addresses still took all ten. Tests first: twelve tries from twelve addresses wait for the log, in four ways (code from the app, recovery code, start of the setup, sign-in before the setup is finished), and somebody else gets an answer. Now they are decided one after the other, and the others wait in memory. Commit.

### Task 10: The limit for the whole account

**Files:** `auth/sign_in.py`, `auth/new_password.py`, `auth/setup.py`, `test_sign_in.py`, `test_recovery_codes.py`, `test_new_password.py`

**Consumes:** `codes_closed_until`, `one_more_wrong_code`
**Produces:** `Mistake.APP_CODES_CLOSED`

- [x] **Step 1: Tests first.** Ten wrong codes from ten addresses. Then a right code from the app: exactly the same "no" as a wrong one, after the same commands, and the code is not used up. A recovery code works. The new password opens it. Without a new password, it opens when the first is 24 hours old, for one more try.
- [x] **Step 2: Tests first, at the same moment.** Nine are counted, and five wrong ones arrive together: one of them is the tenth, and the other four are not looked at.
- [x] **Step 3: Tests first, the brake.** With closed codes, three refused codes fire the tripwire. And three wrong ones and then a right one from one address get in.
- [x] **Step 4:** Write it. The old test with 13 wrong codes gets fewer, because the limit now stops it. Commit.

### Task 11: What strangers leave behind

**Files:** `auth/traces.py`, `auth/limits.py`, `auth/tries.py`, `auth/sign_in.py`, `auth/setup.py`, `events.py`, `test_limits.py`, `test_traces.py` (new), `test_sign_in.py`, `test_events.py`

**Produces:** `PLACES = 20`, `JOINT_PAUSE` (1 hour), `share_of_the_log(...)` in `limits.py`; `leave_trace(session, ip, kind, *, method, reason, always: bool, **details)`; `write_joint_entry(sessions)`; `record_event(..., only_if: bool = True)`

- [x] **Step 1: Tests first, the table of section 6,** each line, also two things at once: tripwire and lock, limit and lock, tripwire and limit. One try, one entry.
- [x] **Step 2: Tests first, very many.** 200 addresses at the same moment: entries of exactly 20, one joint entry. A try with the right password in the middle has its own. An hour later, one joint entry with the exact rest. The sum of all entries is the number of tries.
- [x] **Step 3: Tests first, the places.** The 21st address gets one when another one has been quiet for 24 hours. 100 requests from a locked address: one entry, and 100 in `login_attempt`. A place that lies a year ahead is free.
- [x] **Step 4: Tests first, the same work.** For every kind of "no", with a place, without one, and with a joint entry: the same commands, and `commands_after_the_log` still finds none.
- [x] **Step 5: Tests first, at the same moment.** The owner signs in while a fifth wrong try is calculated: no entry `address_locked`, because nothing is locked. 20 mixed tries from 5 addresses at once: nobody waits for ever.
- [x] **Step 6:** Write it, see them pass, commit.

### Task 12: The two timed jobs

**Files:** `jobs.py`, `worker/program.py`, `auth/old_rows.py` (new), `alerts/letters.py` (their words), `test_worker.py`, `test_traces.py`

**Produces:** `JobName.WRITE_JOINT_ENTRY`, `JobName.DELETE_OLD_ROWS`

- [x] **Step 1: Tests first.** Nothing to tell: no entry. Something untold and the last one is 59 minutes old: none. 60 minutes: one, with the numbers, and then none. Two workers at the same moment: one entry. The nightly job deletes, and it runs once when the PC has slept over it. **More than 10,000 old rows of one kind:** one job deletes all of them, in several calls. When it breaks after the first call, the rows of this call are gone.
- [x] **Step 2:** Write it, see them pass, commit.

### Task 13: `try_it.py 6`

**Files:** `api/tests/tries/lockouts.py` (new), `try_it.py`, `test_try_lockouts.py` (new), `tries/server.py`, `tries/alerts.py`

- [x] **Step 1:** The steps of section 10, each with what came out. A test runs it from start to end, and a second one sees that it says WRONG when a rule is broken. `try_it.py` 2 to 5 still say OK.
- [x] **Step 2:** Run it in `enclave-dev`, read the emails at `http://localhost:8025`, commit.

### Task 14: Look over everything, and the note

- [x] **Step 1:** `clean-code` over the whole branch. Repair what it finds.
- [x] **Step 2:** Every command under "All checks" in `README.md` ends with 0. `api/openapi.json` is up to date.
- [x] **Step 3:** `docs/features/06-lockouts.md` with its part "Skills" and "What is different from the plan", the box in `docs/plans/backend.md`, the line "Now" in `README.md`. Delete the gaps of feature 6 in `handover.md` that are closed. Commit.
- [x] **Step 4:** Look through everything that goes out: no secrets, no email addresses, no names of other projects, nothing about the PC. Write down the owner's test.
- [x] **Step 5:** The first check on GitHub was red. Find the cause, repair it with a test that failed first, and run everything again. What it was stands in the note, under "What is different from the plan".

The next steps have no box, because git and GitHub show them: push, green, merge into `dev`, green, the owner's test, the owner's yes, `production`.
