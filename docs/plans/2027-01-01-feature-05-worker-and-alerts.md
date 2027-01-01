# Feature 5 · Worker and alerts: the plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax.

**Status:** the owner said yes on 2027-01-01, with changes. They are worked in here, and in D38
**Branch:** `backend/05-worker-and-alerts`, from `dev` (`3379b61`)

**Goal:** Everything that matters for the owner's safety reaches them by email and on the open page, and no alert is lost when a part is off.

**Architecture:** A request saves the alert in the same transaction as its entry in the log, and nothing more. A second program, the worker, reads the waiting alerts from the database and sends them. Redis only says "look now". The database also remembers when each timed job ran, and decides who may run it.

**Tech Stack:** `taskiq` 0.13.0, `taskiq-redis` 1.2.4, `redis` 8.2.1, `aiosmtplib` 5.1.5. The WebSocket comes with FastAPI and uvicorn.

**Spec:** D38 (made in task 1), `docs/spec/02-security-model.md` §9, `04-backend.md` §2, §3.7, §6 to §9, `05-frontend.md` §4, `06-ui-screens.md` (Security, Activity, Messages), `08-dev-environment.md`, the rules in `docs/plans/backend.md`

## 1. What the owner decided (2027-01-01)

| | Decision |
| --- | --- |
| 1 | A timed job that was missed runs once when the PC is back. A job that was stopped in the middle starts again by itself. It does no harm when a job runs twice |
| 2 | No alert gets lost. It is saved together with its entry, and Redis only wakes the worker up. When something is off, the alert waits and is tried again, with longer and longer waits, until it is delivered. At worst it comes twice. The email says when it happened, not when it was sent |
| 3 | The first wrong sign-in sends an email at once. The next ones are collected: at most one email every 15 minutes, with the number of tries. **Two kinds count apart, each with its own 15 minutes: the password was wrong, and the password was right.** So the first try with the right password never waits. The tripwire never waits |
| 4 | Always on, without a switch: the tripwire, a used recovery code, a new password, a new authenticator. The switches and how they start: as in `Security.png`. Signing out sends nothing |
| 5 | An email says what happened, when (in the owner's time zone), and what to do if it was not the owner. Never a password, a code, an email address, a file name or a link |
| 6 | The email about a wrong sign-in says when **the password was right** and only the code was wrong. The answer on the page stays the same general "no" |
| 7 | **An email that is on its way counts too.** So tries that come faster than the mail server still make only one email |
| 8 | **The advice fits the moment when the email is sent,** not only its entry |
| 9 | `alert` keeps only the number of its entry, **without a key to `audit_event`.** The tests of the log stay as strict as they are |
| 10 | Every timed job has a **longest time.** After it, the job is stopped and counts as failed |
| 11 | A time in the database that lies in the future, because the clock was wrong, holds back no alert and no job |
| 12 | The worker starts again by itself when it dies. And `PUBLIC_ORIGIN` follows the ports in `.env` |

Not in this feature: `PUT /alerts/rules` and `PUT /alerts/channels` (7), push (8), `GET /alerts/delivery`, Telegram, webhooks and the daily digest (17), a real mail account (18).

## 2. How it works

```mermaid
flowchart LR
  R["A request,<br/>like a sign-in"] -->|"one transaction"| DB[("PostgreSQL<br/>entry + alert")]
  R -.->|"after the saving,<br/>nobody waits for it"| Q[("Redis")]
  Q -.->|"look now"| W["Worker"]
  C["Its clock,<br/>every 5 seconds"] --> W
  W -->|"what waits?"| DB
  W --> M["Mail server"]
  Q -.->|"kind and number"| L["Live line<br/>in the server"] --> P["Open page"]
  L -->|"is this session<br/>still open?"| DB
```

**Tried on 2027-01-01, in throw-away containers. The last three are from the owner:**

| Tried | Result | So |
| --- | --- | --- |
| Kill the worker in the middle of a job | `RedisStreamBroker` keeps it, but looks for it only after **another** job arrived. In a quiet queue it stays there for ever | A timed job puts an empty job into the queue every minute |
| A job that is longer than `idle_timeout` | It starts a second time while the first one still runs | The time is 2 minutes, and no queue job of this feature takes longer than 1. For later features: into the handover |
| Redis stands still, or is gone | Putting a job into the queue takes up to 5 seconds and then fails. `broker.startup()` fails too | Never inside a request. The server starts without it |
| Redis comes back empty | The worker goes on only if it makes its group in the queue again | Our own loop around the receiver: make the group, listen, and after an error wait and begin again |
| Save an alert and its delivery in one SQL command | 0.6 ms, the same with and without rows | The tripwire can't be measured |
| The worker locks the row of the channel with `FOR UPDATE` | A sign-in **waits** for the worker | It locks with `FOR NO KEY UPDATE`. Then the sign-in goes on |
| 11 tries in 3 seconds, and a mail server that takes 2 | 7 emails at once, because nothing is delivered yet | An email on its way counts (section 4) |
| The brake after the tripwire, or after the new password | It does nothing, or it fires the tripwire once more | The advice fits the moment (section 4) |
| `alert` with a key to `audit_event` | `try_it.py 4` says WRONG, and 36 old tests fail | No key |

**Where the parts stand.** Each one knows only those to its right, so there is no circle:

`worker/` → `alerts/` → `jobs.py` → `events.py` → `alert_tables.py` → `db.py`. And `waits.py`, `worker/plans.py` and `alerts/letters.py` know no database, no mail and no Redis.

## 3. The tables (migration `0004_alerts.py`)

| Table | Columns | The server and the worker may |
| --- | --- | --- |
| `alert` | `audit_seq` (key). Only the number of the entry. One row for each entry that must be told | read, add |
| `alert_channel` | `id`, `kind` (only once each), `enabled`, `verified_at`. The migration adds one row: `email`, on. Its address is the one in `owner`, so it has no column for it | read, change `verified_at` |
| `alert_rule` | `name` (key), `enabled`. Two rows now: `sign_in` and `sign_in_failed`, both on | read |
| `alert_delivery` | `audit_seq` + `channel_id` (key, both point to their table), `attempts` (how often its email was tried), `next_try_at`, `delivered_at`, `sent_as`, `latency_ms`. One row for each alert and channel | read, add, change all but the key |
| `timed_job` | `name` (key), `last_run_at` (when the last run **that was finished** began), `running_until`, `run` (a number that counts up), `failures` (in a row), `next_try_at` | read, add, change all but the key |
| `owner` | new: `alerts_seen_up_to`, a number of an entry, at the start 0 | as before |

- **Why no key to `audit_event`:** in real life nothing deletes an entry, so the key protects nothing. But with it, the database refuses `TRUNCATE` with another error than the one of the guard.
- **For feature 17** (`GET /alerts/delivery`): `sent_as` is the smallest number in the same email. So "8 sent" counts emails and not entries. `latency_ms` counts from the moment when the email was allowed to go out.
- Rows in `alert` and `alert_delivery` stay as long as the log, because the log shows "Alerted". They are small.

**How an alert is saved.** `record_event` stays the last step. The entry, its alert and its deliveries are **one** SQL command, and it is the same one for every kind: only its values are different. It adds the row in `alert` if the setup is finished **and** the alert has no switch or its switch is on, and one row in `alert_delivery` for each channel that is on. So what counts is how the switches stood at that moment, not later.

| `Kind` | Alert |
| --- | --- |
| `setup_started`, `signed_out` | never |
| `authenticator_added`, `password_changed`, `recovery_code_used`, `tripwire_fired` | always |
| `signed_in` | switch `sign_in` |
| `sign_in_refused` | switch `sign_in_failed` |
| `test_alert` (new, actor `owner`, group `keys_settings`, result `ok`) | always |
| `job_failed` (new, actor `system`, group `keys_settings`, result `failed`, `details`: `job`) | always |

## 4. Sending

1. **Choose.** One short transaction: lock the channel, take what is due, count the try, and write down when the next one is due. Waits: 1, 2, 5, 10 minutes, then every 15. At most 20 emails in one run, the tripwire first.
2. **Look at the moment,** just before each email: the address of the owner, is the alarm on, was the password changed after that, does the job work again.
3. **Send.** No transaction is open. One connection for all of them, and a new one only after an email that failed. Each step at most 10 seconds, the whole run at most 45. So it has ended before the next try, which comes after 1 minute.
4. **Note it,** right after each email. If the worker is killed before that, the next try comes by itself, and this email comes twice. Both have the same `Message-ID`, so many mail programs show only one.

**What is due?** `due_letters` decides it. It knows no database and no mail.

| | Everything but wrong sign-ins, also the tripwire | Wrong sign-ins, two kinds: *password right* (`wrong_code`, `used_code`) and *password wrong* (all others) |
| --- | --- | --- |
| Emails | One for each entry | One for each kind, with all that wait |
| Never tried | At once | When the last delivered email **of this kind** is 15 minutes old. Without one: at once |
| Tried, not delivered | When `next_try_at` is over | **The whole kind waits** until then, also the newer ones. Then all go together |

- The last line is the rule for fast tries. A try is written down **before** the sending, so an email that is on its way counts as tried.
- **Times in the future hold nothing back.** `is_ahead(until, longest, now)` in `waits.py` believes a time only when it can be true: not further away than its own wait, plus 1 minute for the small steps of a clock. It stands behind `next_try_at`, the 15 minutes after `delivered_at`, and in the clock behind `running_until` and `next_try_at`.
- **Who starts it:** the message in the queue (at once), and the clock every 5 seconds. So an email goes out also when Redis is off. Two runs at the same time don't disturb each other, so the tripwire does not wait for a slow email.
- **The errors of `aiosmtplib` hold the address.** `mail.py` catches them and raises `MailFailed` with the class and the number of the answer, `from None`. Only these two go into the log.
- **When sending fails twice in a row,** that is a failed job too (`job_failed`, `job: deliver_alerts`). The page shows it at once, and the email about it comes when the mail server is back. Sending counts as "works again" only when **no** email that failed is still waiting. Otherwise one email that the server always refuses would make a new alert every half hour, for ever.
- **The first delivered email** sets `verified_at` of the channel. It is the one of `authenticator_added`, so it counts as the test message.

**The texts.** What happened stands in the past, so it stays true when the email is late. Every email ends with: *Enclave never puts a link into an email. An email with a link is a fake. Open Enclave the way you always do.*

| Kind | Subject | What it says | What to do |
| --- | --- | --- | --- |
| `authenticator_added` | Enclave is set up | An authenticator app was connected, and the setup is finished. Alerts come to this address | If it was not you, somebody else has set up this Enclave: switch it off where it runs |
| `signed_in` | New sign-in | Somebody signed in, with your password and a code from your app | **Your password** |
| `recovery_code_used` | A recovery code was used | Somebody signed in with your password and a recovery code. After that, 9 codes were left | **Your password.** If it was not you, somebody also has your list of codes |
| `sign_in_refused`, password wrong | Wrong sign-in, or: 10 wrong sign-ins | `wrong_password`: the password was wrong. `wrong_email`: **the email address was wrong.** Both in one email: the email address or the password was wrong | You have to do nothing, nobody got in |
| `sign_in_refused`, password right | Your right password, with a wrong code | `wrong_code`: your password was right, the code was wrong. `used_code`: the code was used before. For a recovery code: in its own words. Two or more: how many | **Your password** |
| `tripwire_fired` | Somebody has your password | Your right password came with a wrong code, three times in a row. Enclave signed out everybody | **Your password** |
| `password_changed` | Your password was changed | Your owner password was changed, and every other sign-in has ended | If it was not you, somebody else is in your Enclave: switch it off where it runs |
| `test_alert` | Test alert | Somebody pressed "Send test alert". It works | **Your password** |
| `job_failed` | A job did not work | Enclave tried it at least twice, and it failed: *sending alerts* | It works again: nothing. Not yet: look if all parts of Enclave run. `deliver_alerts` works again in any case, because this email has arrived |
| a kind that this version does not know | Something happened | Entry 12 in your log | Look at it in Enclave |

**Your password.** What the reader must do depends on the moment when the email leaves. The first line that fits counts:

| At this moment | The advice |
| --- | --- |
| The tripwire has fired, and there is no new password yet | **Sign in now, and choose a new password yourself.** Who signs in first chooses it. Here the brake would do nothing, and who types three wrong codes first could be too late |
| The password was changed after the newest entry in this email | Your password was changed after that. If that was you, you have to do nothing. If not, switch Enclave off where it runs |
| Nothing of both | If that was you, you have to do nothing. If not: **the brake** |

**The brake** is the only thing that works today, before features 7 and 8: *Sign everybody out at once: on the sign-in page, type your right password with a wrong code, three times. Then sign in with a right code at once, and Enclave asks for a new password. If that does not work, switch Enclave off where it runs. If a newer email from Enclave says something else, do what the newer one says.* "At once" matters: who also has the codes could be faster, and choose the new password.

## 5. The clock

- It runs in the worker, every 5 seconds. For each timed job it asks `is_due(plan, last_run, now)`: **the owner's piece.**
- **The database decides who starts it.** `take` locks the row of the job, asks again if it is due and if nobody runs it, writes `running_until` = now + 2 minutes, and counts `run` up. While the job works, this time moves on every 30 seconds. Two clocks at the same moment: the second one finds the job taken.
- **Killed in the middle:** `running_until` ends, `last_run_at` is still the old one, so the job is due again. Only who has the newest `run` may write the result.
- **Each job has a longest time** (`longest`). After it, the clock stops the job, and that counts as failed. Without it, a job that hangs would run for ever, because its `running_until` always moves on.
- **Failed:** the next try after 5, 15, then every 60 minutes. The **second** failure in a row writes the entry `job_failed`, in the same transaction. The next such entry comes only after the job has worked again.
- **A clock that was wrong:** `last_run_at` in the future makes a job due. `running_until` and `next_try_at` go through `is_ahead` (section 4).
- **Plans:** `Every(minutes)`, `Daily(at)`, `Weekly(day, at)`, in `OWNER_TIMEZONE`.
- **The first real timed job** is `look_for_left_jobs`, every minute, with a longest time of 1 minute: it puts an empty job into the queue, so the broker looks for jobs that a killed worker left behind. When Redis is off for some minutes, this job fails twice, and so the owner hears that.

## 6. The live line: `WebSocket /api/v1/ws`

- **Who:** only `SignedIn`, and only with `Origin` exactly `PUBLIC_ORIGIN`, with the port. Both are checked before the line opens (403). At most 20 lines.
- **It only sends.** Who sends something into it is cut off (1008). `--ws-max-size` is 1024.

| Message | When |
| --- | --- |
| `{"event": "alert.new", "kind": "sign_in_refused", "seq": 12}` | An alert was saved, for each one, also for those that the email collects |
| `{"event": "vault.lock_everywhere"}` | The tripwire has fired |
| `{"event": "session.revoked"}`, then it closes (4401) | This session has ended, for whatever reason |

- **One check for every end of a session.** After each message, and every 30 seconds, one SQL command asks which of the connected sessions are still open. So it does not matter why one ended, or if the message got lost. When the database does not answer, all lines close (1013), and the page connects again.
- **An open line is no click.** And a request with the header `X-No-Click: 1` is none either: the page sends it with everything that it loads by itself. It can only make a session shorter, never longer.
- A page that does not read is closed when 100 messages wait for it.
- **A bug** in it gets a code like E-7Q4K, in the log and as the reason of closing (1011). The same in the worker.

## 7. The routes, all for `SignedIn`

| Route | In | Out |
| --- | --- | --- |
| `GET /alerts/unseen` | | `count`, `newest` (the number of the newest alert, or empty) |
| `PUT /alerts/seen` | `up_to` | 204. It never goes back, and never past the newest entry, so nobody can hide later alerts |
| `GET /alerts/channels` | | For each channel: `kind`, `address`, `enabled`, `verified_at`, `waiting`, `last_sent_at` |
| `GET /alerts/rules` | | `name` and `enabled` of each switch |
| `POST /alerts/test` | | 202. At most one a minute and 10 in 24 hours, otherwise `429 too_many_tests` with `Retry-After` |
| `GET /audit` (there already) | | new in each entry: `alert`, which is `waiting`, `sent` or empty |

## 8. Settings, secrets, containers

| | |
| --- | --- |
| `secrets/redis_url` | With a password, made by `dev_secrets.py`. For `api`, `worker` and `redis`. `docker/redis.sh` reads it, so it is on no command line |
| `secrets/smtp_url` | `smtp://mailpit:1025`, made by `dev_secrets.py`. **Only for `worker`**. `check_compose.py` watches this |
| `PUBLIC_ORIGIN` | For `api`. Made from the same numbers as the ports: `http://localhost:` with `ENCLAVE_WEB_PORT`, and in the real build `ENCLAVE_HOST` with `ENCLAVE_CHECK_PORT`. `check_compose.py` compares it with the port that is really open |
| `OWNER_TIMEZONE` | For `worker`. Starts as `Asia/Colombo`. A wrong name stops the start |
| `worker` | The same image, `python -m enclave.worker`. It gets no `server_master_key`. Healthy = its clock has reached the database within the last minute. So it is healthy in the real build too, where no mail server exists. **`restart: on-failure`:** when it dies, Docker starts it again. So it ends with 0 only when Docker stops it |
| `api` | No longer waits for a healthy Redis, only until it is started. `healthz` still asks only the database, because signing in works without the rest |
| Redis numbers | The building copy uses database 0, tests and `try_it.py` use 1. The names in Redis hold this number, because live messages don't care about it |

**Once, after this branch is there,** the owner runs three commands: `docker compose down`, the one for `dev_secrets.py`, and `docker compose up --build`. The data stays. I write them down for the test.

`smtp_url` takes only `smtp://HOST:PORT` for now. What a real mail account needs goes into the handover for feature 18.

## 9. Comparison with the approved screens

| On the screen | Where it comes from |
| --- | --- |
| `Security`: Email, the address, **On** | `GET /alerts/channels` |
| `Security`: phone push, Telegram, webhook | Features 8 and 17 add their rows |
| `Security`: "Alert me when", 8 switches | `GET /alerts/rules`. Two of them do something now. Each other one comes with its feature and starts as in the picture: new device (8), share link (16), recovery kit and vault key (9), storage account (17), daily digest (17, off), API key (after Gate 4) |
| `Security`: **Send test alert** | `POST /alerts/test` |
| `TopBar`: the bell, "2 unread". `SideMenu`: "Activity & alerts 7" | `GET /alerts/unseen`. **The same number in both places** (the two pictures show different samples). It is 0 again when the owner opens Activity: the page then sends `PUT /alerts/seen` |
| `Activity`: "Alerted" | `alert` in `GET /audit`. The page shows it at `sent` |
| `Activity`: alert delivery, "8 sent · median 3 s", latest alert | Feature 17. What it needs is saved from now on |
| `Messages`: New alert, Signed out from another device, Locked from another device | `alert.new` (and `GET /audit` for the words), `session.revoked`, `vault.lock_everywhere` |
| `Messages`: Connection lost | The page notices it itself |

## 10. How the owner tries it

`docker compose exec api python tests/try_it.py 5`, only in `enclave_test`, with its own small server, its own worker and a clock that the script moves. No real waiting.

1. A made-up owner finishes the setup. The first email arrives.
2. A test page listens. A wrong sign-in: the page hears it at once, and the script shows the email. **You read it at `http://localhost:8025`.**
3. Ten more, and the clock goes 15 minutes on: only one more email, with "10 wrong sign-ins".
4. The worker stops, and a recovery code is used: no email. The worker comes back: the email arrives, with the time when it happened.
5. Three wrong codes with the right password. **The first one has its own email at once:** it does not wait behind the wrong passwords. The third one fires the tripwire, and its email comes at once too. It says: sign in now, and choose a new password yourself. The page hears `vault.lock_everywhere` and `session.revoked`, and its line is closed.
6. A new password, and the clock goes 15 minutes on. Now the late email about the second wrong code arrives. It says that the password was changed after that.
7. A weekly test job was missed for two weeks: it runs once, and then not again.
8. At the end: your own `enclave` is the same as before.

## 11. The owner's piece

`is_due` in `api/src/enclave/worker/plans.py`, about 5 lines. Before it, I explain why slow work leaves the request and how a queue works. The tests are there first. `plan.latest(now)` is ready: it gives the newest planned time that is not later than now.

```python
def is_due(plan: Plan, last_run: datetime | None, now: datetime) -> bool: ...
```

## 12. Smaller calls, with the owner's yes

1. **Two more alerts have no switch:** a job that failed twice, and the test alert. The picture has no switch for them.
2. **The table has only the two switches that already do something.** The other six come with their features. A switch that does nothing would be a false promise.
3. **One number for the bell and the menu,** and opening Activity on one device counts for all of them. Your own sign-ins count too, because you get an alert for them.
4. **The clock runs timed jobs itself,** not through the queue, and it also looks for waiting alerts. So with Redis off, an email does not wait: it goes out some seconds later. The queue is for work that a request hands over. Here that is only "look now", but features 11 to 15 need it.
5. **The brake** is in the emails, because "sign out the others" and "change the password" come only with features 7 and 8. They must then change these texts.
6. The waits: an email after 1, 2, 5, 10, then every 15 minutes. A failed job after 5, 15, then every 60. The live line looks every 30 seconds if its session is still open.
7. Test alert: one a minute, 10 a day. A free mail account may send about 500 emails a day, and whoever uses them up would silence the real alarm.

**Known limits:**

- "Sent" means that the mail server took the email, not that it arrived. An address that is written right but is the wrong one, like `ana` instead of `anna`, can't be changed before feature 7.
- The advice is right when the email leaves. Who reads it hours later may find it old: then the newest email counts.
- A worker that is killed again and again by the same job counts as stopped, not as failed. Docker starts it again each time, but there is no alert about it.
- When more than 10,000 wrong sign-ins wait, they come in more than one email. Feature 6 stops so many tries.

## 13. Skills

| Skill | One thing that it changed |
| --- | --- |
| data-intensive-systems | The alert is saved in the transaction of its entry, and the worker reads it from the database (an outbox). Saving first and then putting it into Redis would lose it when the server stops just between the two. And each run of a job has a number, so a late one can't overwrite the newer one |
| production-readiness | The next try is written down **before** the sending, not after it. So a killed worker needs no repair: the try simply comes again. And one run makes only one connection, so 50 waiting emails don't wait 50 times for a dead mail server |
| software-design-philosophy | I compared two designs: the clock puts due jobs into the queue, or it runs them itself. The second has no doubles in the queue and needs no Redis. And "has this session ended?" is one check, not one message for each reason |
| clean-architecture | `plans.py`, `letters.py` and `waits.py` know no database, no mail and no Redis. So the owner can write `is_due`, and a test can read every email without sending one. And the tables of the alerts stand outside of `alerts/`, otherwise `events.py` and `alerts/` would need each other |
| web-network-performance | A page that does not read gets a limit of 100 messages, and a lost line is noticed by the ping of uvicorn. The skill would take the simpler Server-Sent Events for messages in one direction. It stays a WebSocket, because feature 8 and the spec need it |
| superpowers:writing-plans | The list "Review focus". It asked about a clock of the PC that was wrong: a job whose last run lies in the future would never be due again |

## Global constraints

- A request never waits for Redis, the worker or the mail server. `record_event` is its last step in the database.
- Every refused sign-in: the same commands, the same number of hashes, also when the tripwire fires and when a switch is off.
- Nowhere in the log, in Redis, in an error or in the text of an email: an email address, a password, a code, a token, a file name. The address stands only in `owner`, in `GET /alerts/channels` and in the header `To`.
- No email text has `http`, `www`, `@` or anything that a mail program turns into a link.
- No result store, and no pickle. Jobs in the queue hold no arguments.
- Before the setup is finished, no row in `alert` and no email.
- **The tests of the audit log stay as strict as they are.** No old test gets an exception for alerts.
- Tests and `try_it.py 5` use only `enclave_test` and number 1 in Redis.

## Review focus

1. The PC sleeps in the middle of a job or of an email. After waking, the same worker must not start the same job next to itself (task 6).
2. The clock of the PC was wrong, and a time lies in the future: the last run, the next try, the last delivered email, a job that seems to run. Nothing is held back for a year (tasks 5 and 6).
3. A mail server that takes the connection and then says nothing, or hangs up at one email: the clock, the other jobs and the other emails go on (tasks 5 and 7).
4. An entry with a kind that this version does not know, or with broken details: this email has a general text, and all others still go out (tasks 4 and 5).
5. An alert that waited for two months: the number for its delay still fits into its column (task 5).
6. A page whose laptop sleeps with the line open: the others hear everything, and the memory does not grow (task 8).

---

### Task 1: The decisions

**Files:** `docs/spec/` 02 (§9), 03 (§2, §5), 04 (§2, §3, §3.7, §6, §7, §8, §9), 05 (§4), 06 (top bar, Security, Activity), 07 (feature 5), 08 (§2, §3, §7), 10 (D38), 12, `docs/handover.md`

- [x] **Step 1:** D38 at the end of `10-decisions.md`: section 1, the calls of section 12, the limits. Correct every place that says something else. Known so far: 04 §7 ("After commit, it enqueues `deliver_alert`"), 04 §2 (the columns of the four tables, `state`, `priority`, `target_enc`), 04 §6 (`deliver_alert`), 04 §9 (`ws.py` is `live.py`), 05 §4 (`X-No-Click`), 06 (one number, what "Alerted" means), 08 §2 and §3 (Redis has a password, `redis_url` and `smtp_url` are made by the script). Then search for `alert`, `worker`, `Redis`, `WebSocket` once more.
- [x] **Step 2:** `handover.md`: delete the question and the gap of feature 5. New:
  - **6:** lockouts and blocks use the switch `sign_in_failed`. IP and country go into the texts.
  - **7:** `PUT /alerts/rules` and `PUT /alerts/channels` with step-up. A change there sends an alert itself, **the way it was set before**, also to the old address. So nobody can switch the alarm off quietly. The address can be changed, and the brake in the texts becomes "change your password". And `authenticator_added` then also means a new app, so its text "Enclave is set up" is wrong there.
  - **8:** push as a channel, the switch for a new device, the texts get the device and "sign out the others". The live line is only for `SignedIn`; waiting for an approval needs another way in. Delete the sentence about the missing code of a WebSocket bug.
  - **11 to 15:** a job in the queue that takes longer than 2 minutes starts a second time. So long work must ask the database first who may do it, like a timed job does.
  - **17:** what is saved for `GET /alerts/delivery`, and the digest as a switch that starts off.
  - **18:** a real mail account needs TLS and a sign-in (today only `smtp://HOST:PORT` is accepted), a sender address that belongs to this account, an account of its own that holds no pieces, and room for about 200 emails a day (at most 96 for each of the two kinds of wrong sign-ins). Somebody must look if the first email really arrived. And a restored backup sends its waiting alerts again. **Who can read the owner's mailbox learns from an email that a password was right, so the mailbox needs a second step of its own when signing in.**
  - **Round 2:** the robot browser opens port 8080, but `PUBLIC_ORIGIN` of the real build is 8090.
- [x] **Step 3:** Commit.

### Task 2: Redis with a password, and who gets which secret

**Files:** `docker/redis.sh` (new), `docker/dev_secrets.py`, `docker/check_compose.py`, their tests, `compose*.yaml`, `secrets/README.md`, `.env.example`, `README.md`, `api/pyproject.toml`, `api/uv.lock`, `api/src/enclave/config.py`, `api/tests/unit/test_config.py`

**Produces:** `ServerSettings` (today's `Settings` + `redis_url`, `public_origin`), `WorkerSettings` (`db_app_url`, `redis_url`, `smtp_url`, `owner_timezone`, without `server_master_key`), `load_server_settings(folder)`, `load_worker_settings(folder)`

- [x] **Step 1: Tests first, the helpers.** `dev_secrets.py` makes both new files and never changes one that is there. `check_compose.py` complains about `smtp_url` for anything but `worker`, `redis_url` for anything but `api`, `worker`, `redis`, `server_master_key` for `worker`, a `PUBLIC_ORIGIN` whose port is not the one where the page is open, and a `worker` without `restart: on-failure`.
- [x] **Step 2: Tests first, the settings.** A missing file is named. A wrong `redis_url`, an `smtp_url` with a password or with another beginning than `smtp://`, an unknown time zone, a `PUBLIC_ORIGIN` with a path or without `http`: the start is refused, and the value is not in the text.
- [x] **Step 3:** Write them. By hand: `redis-cli ping` without the password is refused, with it it works, and the password is not in `/proc/1/cmdline`. Process 1 is `redis-server`, so it ends cleanly. With another `ENCLAVE_WEB_PORT`, `PUBLIC_ORIGIN` has it too. Commit.

### Task 3: The alert is saved with its entry

**Files:** `api/alembic/versions/0004_alerts.py`, `api/alembic/env.py`, `api/src/enclave/alert_tables.py`, `jobs.py` (new), `events.py`, `owner.py`, `api/tests/database.py`, `api/tests/integration/test_alert_saving.py` (new), `test_migrations.py`, `test_sign_in.py`

**Produces:** `Alert`, `AlertChannel`, `AlertRule`, `AlertDelivery` in `alert_tables.py`; `TimedJob` and `JobName(StrEnum)`: `DELIVER_ALERTS`, `LOOK_FOR_LEFT_JOBS` in `jobs.py`; `Switch(StrEnum)`: `SIGN_IN`, `SIGN_IN_FAILED`; `Tell(StrEnum)`: `ALWAYS`, `NEVER`; `Kind.alert: Switch | Tell`; `Actor.SYSTEM`

- [x] **Step 1: Tests first.** `SERVER_MAY` with the rights of section 3. Every row of the table of kinds: an alert or none, and one delivery. Both switches off: none for these two, and the four of decision 4 still come. The channel off: an alert, but no delivery. Before the setup is finished: a refused sign-in and a started setup leave no alert, and `authenticator_added` leaves the first one. An undone request leaves none. Saving the alert breaks: error 500, no session, no entry.
- [x] **Step 2: Tests first, nobody can measure it.** `test_every_no_is_the_same_work` also with the switch off. A sign-in goes on while somebody holds the channel with `FOR NO KEY UPDATE`.
- [x] **Step 3:** Write it. `commands_after_the_log`, `HARMFUL` and all other tests of the log stay unchanged and pass. `try_it.py 4` says OK. Commit.

### Task 4: The texts

**Files:** `api/src/enclave/alerts/letters.py` (new), `api/tests/unit/test_letters.py` (new)

**Consumes:** `Kind`, `JobName`
**Produces:** `Told(seq: int, kind: str, at: datetime, details: Any)`; `Moment(must_change_password: bool, password_changed_since: bool, job_works_again: bool)`; `Letter(subject: str, text: str, message_id: str)`; `Collected(StrEnum)`: `PASSWORD_WRONG`, `PASSWORD_RIGHT`; `collected_as(told: Told) -> Collected | None` (empty: it always has its own email); `write_letter(told: Sequence[Told], moment: Moment, zone: ZoneInfo) -> Letter` (more than one only for wrong sign-ins of the same kind)

- [x] **Step 1: Tests first, what it says.** Each kind that can be told has its own text, and a new kind without one fails the test. Each `Mistake` of `sign_in.py` has its own sentence, and `wrong_email` never says that the password was wrong. The whole text of four of them is written out: one wrong password, ten collected ones, the right password with a wrong code, the tripwire. The time is in the owner's zone, with day and date, also for an entry just after midnight UTC.
- [x] **Step 2: Tests first, the moment.** For each kind with the advice **Your password**: alarm on, password changed after that, nothing of both. Alarm on **and** changed after that: the alarm wins. Alarm on: nowhere "wrong code, three times" as an advice. A failed job: works again, not yet, and `deliver_alerts` always works again.
- [x] **Step 3: Tests first, nothing breaks it.** Nothing that a mail program turns into a link, in all of them, at every moment. An unknown kind, `details` that are a list, a missing or unknown `reason`: a general text, no error, and nothing about the password. The same entries give the same `message_id`, and the same number in another Enclave gives another one.
- [x] **Step 4:** Write it, see them pass, commit.

### Task 5: Sending

**Files:** `api/src/enclave/waits.py`, `api/src/enclave/alerts/mail.py`, `sending.py` (new), `api/tests/fakes/mail_server.py` (new), `api/tests/unit/test_waits.py`, `test_due_letters.py` (new), `api/tests/integration/test_sending.py` (new)

**Consumes:** `write_letter`, `collected_as`, `Told`, `Moment`
**Produces:** `is_ahead(until: datetime, longest: timedelta, now: datetime) -> bool`, `wait_after(tries: int, waits: Sequence[timedelta]) -> timedelta`; `MailServer(smtp_url: SecretStr)` with `line() -> AsyncContextManager[MailLine]`, `MailLine.send(letter: Letter, to: str) -> None`, `MailFailed(kind: str, status: int | None, unreachable: bool)`; `Waiting(told: Told, attempts: int, next_try_at: datetime | None)`, `Due(told: tuple[Told, ...], attempts: int, since: datetime)`, `due_letters(waiting, last_delivered: Mapping[Collected, datetime], now) -> list[Due]`; `async deliver_alerts(parts: SendingParts) -> Sent(delivered: int, failed: int)`, where `SendingParts` holds `sessions`, `mail`, `zone` and `clock: Callable[[], datetime]`

- [x] **Step 1: Tests first, the mail server.** The fake one can refuse the connection, say nothing, be slow, refuse the address with an answer that repeats it, and hang up before or after it took the email. Each time `MailFailed`, and the address is nowhere: not in the error, its causes, our log in `dev` and in `prod`, the database.
- [x] **Step 2: Tests first, what is due.** One wrong sign-in: at once. Ten more: nothing until 15 minutes are over, then one email with 10. **Wrong passwords first, then the right one: its email goes out at once, and both kinds have their own 15 minutes.** The tripwire in the middle of it: at once. Two sign-ins: two emails. The waits 1, 2, 5, 10, 15, 15. While the mail server is off for 2 hours: one email for each kind after it, not eight. **Times in the future:** `next_try_at` next year, `delivered_at` next year: due now. A clock that steps back by 2 seconds while an email is on its way: no second email.
- [x] **Step 3: Tests first, a slow mail server.** **11 tries in a row, and for each a run of its own, while the server takes its time for every email: 1 email. After 15 minutes one more, with 10.** The tripwire in the middle of a slow email: it arrives first.
- [x] **Step 4: Tests first, nothing is lost.** Stopped after the sending and before the note: it comes again with the same `Message-ID`. Two runs at the same moment: one email. One email that the server always refuses, one where it hangs up, one that breaks our own code: all others go out. A dead mail server and 20 emails: one connection, not 20. The address of the owner and the moment are read when it is sent: with the tripwire or a new password between the entry and the sending, the advice is the new one. `sent_as`, `latency_ms` (also after two months) and `verified_at` are right.
- [x] **Step 5:** Write it, see them pass, commit.

### Task 5b: The setup refuses a wrong address

Added by the owner on 2027-01-01, after task 5. Before, the setup took addresses like `anna@example,com`, and `mail.py` sent nothing to them.

**Files:** `api/src/enclave/mail_address.py` (new), `auth/fields.py`, `alerts/mail.py`, `api/tests/unit/test_mail_address.py` (new), `api/tests/integration/test_setup.py`, `test_sign_in.py`

**Produces:** `is_one_address(text: str) -> bool`

- [x] **Step 1: Tests first.** The seven addresses of the owner: 422, and nothing typed is repeated. For about 200 odd addresses, the setup takes exactly those that an email goes out to. Who already has such an address can still sign in.
- [x] **Step 2:** One function for the setup and for `mail.py`, correct the known limit in D38, commit.

### Task 6: The clock

**Files:** `api/src/enclave/worker/plans.py`, `clock.py` (new), `jobs.py`, `api/tests/unit/test_plans.py`, `api/tests/integration/test_clock.py` (new)

**Consumes:** `is_ahead`, `wait_after`, `TimedJob`, `JobName`
**Produces:** `Plan` (`latest(now: datetime) -> datetime`), `Every(minutes: int)`, `Daily(at: time, zone: ZoneInfo)`, `Weekly(day: int, at: time, zone: ZoneInfo)`, `is_due(plan, last_run, now) -> bool`; `TimedWork(name: JobName, plan: Plan, longest: timedelta, work: Callable[[], Awaitable[None]])`, `Clock(sessions, works, now)` with `async tick() -> None`; in `jobs.py` `async note_failure(session, name: JobName) -> None`, `async note_success(session, name: JobName) -> None`

- [x] **Step 1: Tests first, `latest`.** Each plan just before, exactly at and just after its time. The owner's zone, and one with summer time in both nights of the change.
- [x] **Step 2: Tests first, `is_due`.** It never ran: due. Ran after the newest planned time: not due. Exactly at it: not due. Missed once, missed for two weeks: due, and after one run not due. It began before the planned time and ended after it: due. The last run lies in the future: due.
- [x] **Step 3: Explain** why slow work leaves the request, and how a queue works. **The owner's piece:** leave `TODO(human)` with a hint in `is_due`, and stop here.
- [x] **Step 4: Tests first, `Clock`.** Two clocks at the same moment: one run. Missed for two weeks: one run. Killed in the middle: again after 2 minutes, and not before. A job of 10 minutes is not started twice. After a sleep of an hour in the middle of a job, the same worker does not start it again. An old run that ends late changes nothing. Fails once: no entry. Twice: one. Five times: still one. Works, and fails twice again: the second one. **A job that hangs: it is stopped after its longest time, twice makes one `job_failed`, and the other jobs go on in the meantime.** `running_until` and `next_try_at` next year: it starts now.
- [x] **Step 5:** Write it, see them pass, commit.

### Task 7: The worker, and how it wakes up

**Files:** `api/src/enclave/news.py` (new), `events.py`, `db.py`, `main.py`, `worker/broker.py`, `worker/__main__.py` (new), `middleware.py`, `errors.py`, `compose*.yaml`, `api/tests/worker.py` (new), `api/tests/integration/test_worker.py`, `test_news.py` (new), `conftest.py`

**Consumes:** `deliver_alerts`, `Clock`, `note_failure`, `note_success`
**Produces:** `News(seq: int, kind: Kind, alert: bool)`, which `record_event` leaves in `session.info["news"]`; `Announcer(redis_url)` with `tell(news: Sequence[News]) -> None` (never waits, keeps at most 1000) and `async run()`; `async saving(sessions, announcer) -> AsyncIterator[AsyncSession]` (saves, then tells), used by `db_session` and by the worker; `make_broker(redis_url) -> RedisStreamBroker`; for tests `running_worker(clock)`

- [x] **Step 1: Tests first, the request.** Redis off, silent, or with a wrong password: every route of the sign-in gives the same answer, no slower than 50 ms more, and the alert is in the database. The server starts without Redis. Nothing is told before the saving, and nothing when the request was undone. What goes into Redis: number, kind, yes or no.
- [x] **Step 2: Tests first, the worker.** A wrong sign-in: the email arrives within 2 seconds. Redis off: within 10. Redis comes back empty: the next wake-up works. A queue job whose worker was killed comes again in a quiet queue. A bug in a job: a code like E-7Q4K in the log, and the worker goes on. An unknown or broken message in the queue: it goes on. The mail server is off: one `job_failed` after the second try, and no more until everything is delivered. One email that is always refused, while others go out: also only one. No result and no pickle in Redis. SIGTERM: it ends within 10 seconds, with 0. **One of its parts dies: it ends with an error, never with 0.**
- [x] **Step 3:** Write it, with `idle_timeout` 2 minutes, `unacknowledged_lock_timeout` 10 seconds, `consumer_id` `"0"`, `maxlen` 1000, connecting at most 2 seconds. The worker in both builds: healthy without a mail server, not healthy when the database is gone. By hand: kill it, and **Docker starts it again**, also in the building copy. While building it starts again after a saved file. Measure its memory. Commit.

### Task 8: The live line

**Files:** `api/src/enclave/live.py` (new), `auth/sessions.py`, `main.py`, `api/Dockerfile`, `compose.override.yaml`, `api/tests/page.py` (new: a page that listens), `api/tests/examples/live_messages.json`, `api/tests/integration/test_live.py` (new)

**Produces:** `Hub(sessions, redis_url)` with `async run()`, `async check() -> None`; `open_sessions(session, ids: Collection[UUID]) -> set[UUID]` and `find_visitor(sessions, token, *, click: bool) -> Visitor` in `auth/sessions.py`

- [x] **Step 1: Tests first, who gets in.** No cookie, an ended session, in the setup, after the tripwire: 403. `Origin` missing, another port, `https` for `http`, `null`, a name that only begins the same: 403. The right one: in.
- [x] **Step 2: Tests first, what it says.** The three messages exactly as in the file of examples. The tripwire: both messages on every page, then closed with 4401. Signing out in one tab: the other tab of this session hears it, another session does not. A new password: all others.
- [x] **Step 3: Tests first, when things go wrong.** The message got lost: closed after the next check. 30 minutes without a click and 12 hours: closed, although the line was open. Connecting again and requests with `X-No-Click` don't move `last_active_at`, and the same request without it does. The page sends something: 1008. A page that does not read: closed, the others hear everything. The database is gone: 1013. Redis gone and back: it hears again. A bug: 1011 with its code, and the same code in the log. Line 21: refused.
- [x] **Step 4:** Write it, see them pass. By hand: through Vite and through Caddy, and through Vite with another `ENCLAVE_WEB_PORT`. Commit.

### Task 9: The routes

**Files:** `api/src/enclave/alerts/routes.py` (new), `audit.py`, `main.py`, `api/openapi.json`, `api/tests/integration/test_alert_routes.py` (new), `test_audit.py`, `test_sessions.py` (`WHO_MAY`)

- [x] **Step 1: Tests first.** Each row of section 7. `PUT /alerts/seen`: back, past the newest entry, 0, below 0, text. Two test alerts at the same moment: one. The 11th within 24 hours: 429, with the right `Retry-After`, and no entry. `alert` in `GET /audit`: waiting, sent, empty, and for ten collected ones `sent` in all of them.
- [x] **Step 2:** Write them, save the list of routes, see them pass, commit.

### Task 10: The owner tries it

**Files:** `api/tests/tries/alerts.py` (new), `tries/server.py`, `try_it.py`, `README.md`, `api/tests/integration/test_try_alerts.py` (new)

- [x] **Step 1: Tests first.** Exit 0 twice in a row, "WRONG" nowhere, under 60 seconds. With a worker that sends nothing: the script says WRONG. It reads only its own emails (each run has its own address) and deletes none. `enclave` and number 0 in Redis are the same as before.
- [x] **Step 2:** Write the eight steps of section 10, see them pass, run it in a real Windows PowerShell, look at the emails in the browser, commit.

### Task 11: Review, checks, note

- [x] **Step 1:** `clean-code` as a review of the whole branch. Break every rule once on purpose, to see that a test notices it. Measure the time of each "no" again, with the tripwire.
- [x] **Step 2:** Every command under "All checks" ends with 0.
- [x] **Step 3:** The note `docs/features/05-worker-and-alerts.md` with the part "Skills", the box in `docs/plans/backend.md`, commit.

The next steps have no box, because git and GitHub show them: push, green, merge into `dev`, green, the owner's test, the owner's yes, `production`.
