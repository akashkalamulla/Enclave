# 05 · Worker and alerts

## What it does

Enclave has a second program now, the worker. It does what no request should wait for. It sends you an email when something happens that matters for your safety, and it runs the jobs that have a fixed time. When a part is off, the email waits and comes later. And a page that is open hears at once what happens. There are no screens for this yet: `python tests/try_it.py 5` plays everything, and you read the emails at `http://localhost:8025`.

## How it works

- **The logic in plain words**
  - **Slow work leaves the request.** A mail server can need many seconds. So a sign-in only writes down that there is an alert, and answers. The worker sends the email.
  - **The alert is saved together with its entry in the log, or both are not.** So no alert can get lost between the two.
  - **Redis only says "look now".** What is to do stands in the database, and the worker also looks there by itself every 5 seconds. So without Redis the email comes some seconds later, and not never.
  - **Each try is written down before the email goes out,** with the time of the next one: after 1, 2, 5, 10, and then every 15 minutes. So two workers never take the same email. And when a worker is killed in the middle, the email comes again by itself. At worst it comes twice.
  - **Wrong sign-ins are collected.** The first one sends an email at once. After that there is at most one every 15 minutes, with the number of tries. Tries with a wrong password and tries with the right one count apart, so the first try with your right password never waits. The tripwire never waits either.
  - **The advice fits the moment when the email goes out.** After the tripwire it says: sign in now, and choose a new password yourself. When you have changed the password in the meantime, it says that there is nothing to do.
  - **The clock.** The database remembers the last run of each timed job. You wrote the function that decides if a job is due now (`is_due` in `api/src/enclave/worker/plans.py`). So a job that was missed for two weeks runs once. While a job works, it says so every 30 seconds. When nobody says it any more, the job is free again after 2 minutes.
  - **The live line** is a WebSocket. It only sends, and only two things: what has happened, and the number of the entry. After each message and every 30 seconds it looks if its session is still open.
- **Data:** five new tables, and one new number in `owner`: up to which alert you have seen them. No email address stands in the new tables or in Redis.

| Table | What is in it |
| --- | --- |
| `alert` | The number of each entry that is an alert |
| `alert_channel` | The ways to you. Today one: the email |
| `alert_rule` | How the switches stand. Today two, both on: a new sign-in, a wrong sign-in |
| `alert_delivery` | For each alert and each way: how often it was tried, when it comes again, when it went out |
| `timed_job` | For each job: its last run, until when somebody works on it, how often it failed in a row |

- **API:** 5 new routes and the live line, all only for who is signed in. And each entry in `GET /audit` says in `alert` if its email still waits or went out.

| Route | What it gives |
| --- | --- |
| `GET /alerts/unseen` | For the bell: how many alerts you have not seen, and the number of the newest one |
| `PUT /alerts/seen` | You have seen all alerts up to this number, on every device |
| `GET /alerts/channels` | The ways to you: is it on, has it ever worked, how many alerts wait |
| `GET /alerts/rules` | How the switches stand |
| `POST /alerts/test` | Sends a test alert. At most one a minute and 10 in 24 hours |
| `WebSocket /ws` | `alert.new`, `vault.lock_everywhere`, `session.revoked` |

- **Files:** `events.py` (which entry is an alert), `alert_tables.py`, `jobs.py` (the tables), `alerts/` (`due.py`: what may go out now, `letters.py`: the texts, `mail.py`: the way to the mail server, `sending.py`, `routes.py`), `news.py` and `queue.py` (the way through Redis), `live.py`, `loops.py` (everything that goes on for ever), `waits.py`, `mail_address.py`, `worker/` (`program.py` puts it together, `clock.py`, `plans.py`, `postman.py`, `alive.py`), the migration `0004_alerts.py`, `docker/redis.sh`.

**For the next features**

| You want to | Do this |
| --- | --- |
| Make an alert of a new kind of entry | The last word of its line in `Kind` in `events.py`: `Tell.ALWAYS`, `Tell.NEVER` or a `Switch`. Then its text in `alerts/letters.py`. Without a text, a test fails |
| Add a switch | One word in `Switch` in `alert_tables.py`, and its row in a migration. Without the row it counts as off |
| Run something every night | A `TimedWork` in `worker/program.py`: a name in `JobName`, a plan like `Daily`, and its longest time. It must do no harm when it runs twice |
| Hand over slow work from a request | One word in `QueueJob` in `queue.py`, and its function in `worker/program.py`. The queue holds only the name, and what is to do stands in the database. It is stopped after 100 seconds, so cut long work into short jobs |
| Tell an open page something | `_tell` in `live.py`. Only a word and a number, never a name |
| Load something in the page without a click | With the header `X-No-Click: 1`. Otherwise an open page would keep its session alive for ever |
| Work in a test with the worker, a mail server or a page that listens | `running_worker` in `api/tests/worker.py`, `FakeMailServer` in `api/tests/fakes/mail_server.py`, `open_page` in `api/tests/page.py`. And `until` in `api/tests/helpers.py` waits for what happens in the background |

## Security notes

| What could go wrong | What stops it |
| --- | --- |
| The server, the worker, Redis or the mail server stops, and an alert is lost | It stands in the database, and it got there together with its entry. Tested with each part off |
| Somebody fills your mailbox, so that you miss the email that matters | Wrong sign-ins are collected, and the tripwire goes out first |
| From the time of an answer, a thief learns that the password was right | The same commands for every "no". Measured: 79 to 84 ms with the app, 143 to 150 ms with a recovery code, and the same when Redis is off |
| Signing in waits for Redis or for the worker | No request ever asks them. Tested with a Redis that is off, one that has another password, and one that never answers |
| An email gives something away | From the log, only numbers and times get into a text, never a word. A test reads every text and looks for everything that a mail program would turn into a link, also an email address or a phone number |
| The mail server repeats your address in an error, and then it stands in the log | The text of such an error never leaves `alerts/mail.py` |
| A stranger gets your alerts | No email goes out before the setup is finished. And an address that a mail program would read in another way is refused |
| Another program on your PC opens the live line with your cookie | The line checks the exact address of the page, with the port |
| A page still listens after it was signed out | Its session is looked at after each message and every 30 seconds |
| An open page keeps its session alive for ever | The live line is no click, and neither is a request with `X-No-Click` |
| Who can write into Redis runs code in Enclave | Redis has a password, a job is only a name, and no results are saved there |
| The worker dies or a job hangs, and nobody notices | Docker starts the worker again. A job is stopped after its longest time. When it fails twice in a row, you get an alert |

**The known limits**

- "Went out" means that the mail server took the email, not that it arrived.
- The advice is right when the email goes out. Who reads it hours later may find it old. Then the newest email counts.
- Who can read your mailbox learns from an email that a password was right. So the mailbox needs a second step of its own when signing in.
- Until feature 7, an address that is written right but is the wrong one can't be changed, like `ana` instead of `anna`.
- An address with letters like ä needs a mail server that knows such addresses. The test mailbox does.
- While Redis is off, an open page can miss a message. A session that has ended is still found within 30 seconds.
- A job from the queue that failed does not come again. What is still to do stands in the database.
- A worker that is killed again and again by the same job counts as stopped, not as failed. Docker starts it again each time, but no alert says so.
- When more than 10,000 wrong sign-ins wait, they come in more than one email. Feature 6 stops so many tries.
- One entry with an impossible time (the year 20000) that is an alert stops all emails. Only somebody who can write into the database can do that, and they could also mark every alert as "went out".

## How to test it by hand

1. New secret files, only the first time. In `C:\Enclave`, one after another: `docker compose down`, `docker compose run --rm tools python /docker/dev_secrets.py`, `docker compose up --build -d --wait`. This never changes a secret file that is there.
2. `docker compose exec api python tests/try_it.py 5`. It needs about 40 seconds. It uses only the database `enclave_test`, with its own worker, and at the end it shows that your own `enclave` is the same as before.
3. Open `http://localhost:8025`. The ten newest emails are from this run. None holds a link: a search for `http` finds nothing.
4. Try an address that no email can go out to. The answer is 422, and nothing is saved:

   ```powershell
   curl.exe -s -i -H "Content-Type: application/json" -d '{\"email\":\"anna@example,com\",\"password\":\"only-a-test-password\"}' http://localhost:5173/api/v1/setup
   ```

5. "Save" a file of the server. The worker sees it and ends, and Docker starts it again. After 20 seconds, the last two lines of its log are `code_changed` and `worker_started`:

   ```powershell
   (Get-Item api\src\enclave\__init__.py).LastWriteTime = Get-Date
   Start-Sleep 20
   docker compose logs --tail 2 worker
   ```

6. Switch Redis off, and start the command of step 2 again. It ends with "2 things came out wrong", and that is right:
   - The first one is the page that listens. Without Redis, nobody can tell an open page that something has happened. The story stops there.
   - The second one is "No other email has come". One did: the email about the wrong password. Without Redis it comes some seconds later, and the story no longer waits for it. So both emails up to this point are in the mailbox.

   The lines in `{ }` are the log: each part says once that Redis is gone.

   ```powershell
   docker compose stop redis
   docker compose exec api python tests/try_it.py 5
   docker compose start redis
   ```

## Tests added

- **server (593 new, 1068 together):** each part switched off, and a Redis and a mail server that are slow or never answer; 11 tries in a row while the mail server takes its time: one email; every text of every email; each kind of entry with its switch on and off; two workers at the same moment; a worker that is killed in the middle; a job that was missed, hangs, fails, or does not want to stop; 2 clocks that start the same job; the live line with a wrong address of the page, after signing out, after the tripwire, and with a page that does not read; that your address gets into no log and no other table, and that only a number, a word and yes or no get into Redis; the try-it command, also with a worker that sends nothing.
- **Docker helpers (7 new, 70 together):** who may have which secret, that Docker starts a dead worker again, that the address of the page follows its port.
- **240 rules were broken on purpose, one after another.** 238 were noticed. The other two make no difference.
- **By hand, with the real worker (2027-01-01):** it was killed six times while it was sending, the hard way (SIGKILL), and Docker started it again each time. All 7 alerts arrived, 4 of them twice, none more often.

All commands are in `README.md` under "All checks".

## Skills

| Skill | One thing that it changed |
| --- | --- |
| data-intensive-systems | The alert is saved in the transaction of its entry, and the worker reads it from the database. Saving first and then putting it into Redis would lose it when the server stops between the two |
| production-readiness | The next try is written down before the sending, not after it. So nobody must repair anything after a worker was killed |
| software-design-philosophy | I compared two designs: the clock puts due jobs into the queue, or runs them itself. It runs them itself. So nothing stands in the queue twice, and it needs no Redis |
| clean-architecture | `due.py`, `plans.py`, `letters.py` and `waits.py` know no database, no mail and no Redis. So you could write your piece with simple tests |
| web-network-performance | A page that does not read is dropped. The skill would take the simpler Server-Sent Events for messages in one direction. It stays a WebSocket, because the spec and feature 8 need it |
| clean-code | The review found a false alarm: two short errors of the database, weeks apart, counted as "twice in a row". And three places that stop something did it in three ways. Now it is one function |
| superpowers:writing-plans | The list "Review focus". It asked about a PC whose clock was wrong: a job whose last run lies in the future would never have been due again |
| superpowers:executing-plans | A diary of my decisions while building. The next part comes from it |
| superpowers:test-driven-development | A test that never ended showed a real bug: after a stop at a bad moment, a job would have said "I still work on it" for ever |
| superpowers:verification-before-completion | I ran every command of this note in a real Windows PowerShell. So I saw that the server wrote a useless line into the log every few seconds while Redis was off. That is repaired |

The review of the branch was done by the same Claude that wrote it.

## What is different from the plan

- **The setup refuses an address that no email can go out to.** You asked for it while I was building. The setup and the sending ask the same function.
- **It also refuses signs that nobody sees,** which can be copied along with an address. They have the same effect: no alert would ever arrive.
- **The sessions of the database tell the news by themselves,** after the saving. The plan had a function that each route must call. So nobody can forget it, or do it too early.
- **Every entry wakes up the worker,** also one without an alert. So each "no" is the same work.
- **A page that takes nothing for 5 seconds is dropped.** The plan had a limit of 100 messages. But closing a line also waits for a page that does not read.
- **Who is not signed in gets 401 from the live line,** like from every other route, and not 403.
- **For "sending failed twice in a row", the tries of the same email count,** and looks that break one after another. So two emails that fail at the same moment are no false alarm.
- **While you build, the worker looks by itself for changed files,** ends, and Docker starts it again.
- **Number 0 in Redis is not compared by the try-it command.** Your own worker writes there all the time. The command itself uses number 1.

The decisions of the owner are D38 in `docs/spec/10-decisions.md`.

## Open questions or follow-ups

All of them are in `docs/handover.md`.

- **Feature 6** makes the lockout an alert too, and stops somebody who tries thousands of passwords.
- **Feature 7** adds the routes that change the switches and the address. Each change sends an alert itself, the way it was set before. And a second authenticator needs another text than "Enclave is set up".
- **Feature 8** adds push and the new device. The emails then say "sign out the others" instead of the way with three wrong codes.
- **Feature 17** counts how fast the alerts went out. Everything that it needs is saved from now on.
- **Feature 18** needs a real mail account, with a second step of its own when signing in.
