# 06 · Lockouts

## What it does

Who tries to sign in and is wrong five times has to wait: 15 minutes, then 1 hour, then 24 hours. You get an email, and from another device you can still sign in at the same moment. A second limit counts for the whole account: after ten wrong codes with your right password, codes from the app are refused for a while, wherever they come from. A recovery code still works. And however many addresses a stranger uses, they can't fill your log, your disk or your mailbox any more. There are no screens for this yet: `python tests/try_it.py 6` plays everything, and you read the emails at `http://localhost:8025`.

## How it works

- **The logic in plain words**
  - **A try is counted before the slow calculation,** and a complete sign-in takes it back. Counted after it, 50 tries at the same moment would all get through, because none of them would know of the others.
  - **Each address counts by itself.** The fifth wrong try locks it. You wrote the function that says for how long (`next_lock` in `api/src/enclave/auth/limits.py`). The count is 0 again after a complete sign-in from there, or after 24 hours without a wrong try. A lock is only for signing in: who is in already goes on working, and can sign out.
  - **The page hears two numbers:** how many tries are left, and how long the lock lasts. They are the same whatever was wrong, also when the tripwire fires. Otherwise they would tell that the password was right.
  - **Who is asking?** Only Caddy may tell the server the address of a visitor, and Vite while you build. Each part on the way adds who talked to it, at the right end of a list. So the server goes back from there, over the PC itself and Docker, and the first address that is not ours is the visitor. What stands left of it, they can have made up. From IPv6 a whole network (`/64`) counts as one, because one visitor owns all of it. In Tailscale each device counts by itself. `127.0.0.1` means the PC where Enclave runs.
  - **The limit for the whole account.** A thief with your password could guess codes from thousands of addresses. So after ten wrong codes in 24 hours, every code from the app is refused, also a right one, until the first of the ten is 24 hours old. That leaves a chance of about 1 in 33,000 a day. The page says the same "no" as always. The email tells you the rest: until when, and that a recovery code works. A new password sets the count back to 0.
  - **What a stranger leaves in the log has an end.** At most 20 addresses a day get entries of their own. All others share one joint entry: at once, and then at most one an hour, with the number of addresses and of tries. But a try with your right password always gets its own, until the limit for the account is reached.
  - **`login_attempt` still counts every request,** now in one row for each address and quarter of an hour. So your midnight is always a border between two rows, and a chart can show each day.
  - **Old rows go at night, at 4:00.** The server may still delete nothing. A function in the database does it, and it takes only what is old enough: tries and sessions after 90 days, the counts of an address after 2.
  - **A request may be 64 KB long.** The server counts the bytes itself, so it does not matter what the request says about its size.
  - **A flood of tries leaves room for you.** They wait for their turn in the memory of the server, and not in the database. So connections stay free for who is signed in.
- **Data:** three new tables, and changes in three old ones. All counts stand in PostgreSQL, so they also hold when Redis is off.

| Table | What is in it |
| --- | --- |
| `ip_lockout` | For each address: its wrong tries since the last lock, how many locks in a row, and until when it is locked |
| `logged_ip` | What the log has already said about an address. So it does not say the same again and again |
| `joint_entry` | One row: how many addresses and tries the next joint entry has to name |
| `login_attempt` | Now one row for each address, quarter of an hour and kind of try, with a number. Before, each try had a row |
| `owner` | New: when the last wrong codes came, at most ten |
| `session` | New: from which address it began |

- **API:** two new routes, and more in the old ones.

| Route | What it gives |
| --- | --- |
| `GET /auth/tries` | For everybody: how many tries this address has left, and how long the next lock lasts. The sign-in page asks it before the first try |
| `GET /security` | How many recovery codes are left, and the rules for locks. Only for who is signed in |
| `POST /auth/password`, `/auth/recovery-code`, `/setup` | New: `423 locked` with the time. And each `401` says how many tries are left |
| `GET /audit?ip=` | Finds every entry of an address. Each address of an IPv6 network finds the whole network |
| `GET /sessions` | Each one says from where it began |
| Every route | `413 too_large` for more than 64 KB |

- **Files:** `ip.py` (who is asking), `body_limit.py`, and in `auth/`: `limits.py` (all rules, without a database), `tries.py` (the counting), `turns.py` (whose turn it is), `traces.py` (what a try leaves behind), `old_rows.py`, `security.py`, and `passwords.py` (one place in the line for each request). The texts are in `alerts/letters.py`. The migration is `0005_lockouts.py`. Who may tell an address also stands in the `Caddyfile` and in `web/vite.config.ts`.

**For the next features**

| You want to | Do this |
| --- | --- |
| Add another way to sign in, like a passkey | `async with counted_try(parts, ip, method) as counted:` around it, each slow calculation with `counted.place`, and the decision inside `parts.turns.to_decide()`. Then `forget_tries` for a yes, and `leave_trace` for a no. `auth/sign_in.py` shows it |
| Block an address for another reason, like a ban | `leave_trace` with `Kind.ADDRESS_BLOCKED`. It makes at most one entry in 24 hours |
| Write an entry from a request | The address is now a part of `record_event`: `visitor.ip` for who is signed in, `VisitorIp` for everybody else, and `None` for a job of the worker |
| Let a route take more than 64 KB, like the pieces of a file | `body_limit.py`. Today there is one limit for all |
| Delete old rows of another table | In the function `delete_old_rows()`, with a new migration. Look only at a time that the server can't set back |
| Be somebody far away in a test | `Browser(app, "203.0.113.7")`. Without an address, each browser has one that nobody else has |
| Begin a test just before a limit | `one_try_left`, `wrong_codes_before` and `no_place_left` in `api/tests/signing_in.py` |

## Security notes

| What could go wrong | What stops it |
| --- | --- |
| Somebody guesses your password | Five tries, then a lock. One address has about 15 tries a day |
| A thief has your password and guesses the code from very many addresses | The limit for the whole account. And the third wrong code in a row has signed everybody out already |
| 50 tries at the same moment | Each one is counted before its calculation. Tested: 50 at once, 5 calculations |
| Somebody makes up an address, to get more tries or to lock you out | Nobody gets to the server past Caddy, and a check refuses an open port for it. Caddy believes only the PC itself and Docker |
| From the answer or its time, somebody learns that the password was right | The same answer after the same commands, whatever was wrong, also when the tripwire fires, an address gets locked or the codes are closed, and whether the log gets an entry or not. Measured: 92 to 96 ms with the app, 159 to 166 ms with a recovery code. The kind that stood out was measured again, 250 times: no difference |
| A stranger fills the log, the disk or the mailbox | 20 addresses a day, one joint entry an hour, one row for each quarter of an hour, and emails that are collected. Old rows go every night |
| A flood hides the one try that has your right password | It has its own entry, and its email waits for no wrong password. Tried with 200 addresses: the email was there less than a second after the answer |
| A flood of tries takes all connections to the database | At most 4 tries are counted at the same moment, and they are decided one after the other. Measured with 200 addresses: who was signed in waited 0.7 seconds at most |
| The email does not say why a right code fails | It does: the password was right, until when codes are refused, and that a recovery code works |
| Somebody takes over the server and wants to delete the traces | The server's role can delete nothing. The function looks only at times that the server can't change, for tries and for sessions |
| One huge request fills the memory | 50 MB that say their size: nothing is read. Without a size: about 80 KB |
| The clock of the PC was wrong, and a lock lies a year ahead | A time that lies further ahead than it can be counts as over |
| A mail program makes a link out of an address | It stands in brackets: `203[.]0[.]113[.]7` |

**The known limits**

- A program on the PC itself can name any address. It gets around the limit for one address, but never around the limit for the whole account.
- Devices behind the same IPv4 address count as one, for example in a mobile network. So a stranger there can also lock your phone. Another device then still works.
- A thief with your right password can keep the codes from the app refused, by trying again each time. A recovery code and a new password end that.
- Very many addresses can fill the line of the passwords. Then you hear "busy" too when you sign in. Who is signed in does not notice it.
- Somebody behind the same address can see how many tries are left there, but nothing more.
- The country and Tor checks do not exist yet. They must be there before anybody else can reach Enclave (D39).
- Nobody cuts off a request that never ends. 300 of them did no harm.

## How to test it by hand

1. Start the building copy: `docker compose up --build -d --wait`. This also brings the new tables into your database.
2. `docker compose exec api python tests/try_it.py 6`. It needs about one minute. It uses only the database `enclave_test`, with its own server and worker, and at the end it shows that your own `enclave` is the same as before.
3. Open `http://localhost:8025`. The newest emails are from this run, and each one says what happened, from where, and what you can do. None holds a link.
4. Now with your own hands, in your building copy. Six wrong tries, one after the other. You see 4, 3, 2 and 1 tries left, and then twice `locked`, with the seconds. This writes five entries and one more about the blocked try into the log of the building copy:

   ```powershell
   1..6 | ForEach-Object { curl.exe -s -w '  %{http_code}\n' -H "Content-Type: application/json" -d '{\"email\":\"anna@example.com\",\"password\":\"only-a-test-password\",\"code\":\"000000\"}' http://localhost:5173/api/v1/auth/password }
   ```

   And this is what the log says about it, the newest entry first. As long as you have done no setup in your building copy, the reason is `setup_not_finished`:

   ```powershell
   docker compose exec postgres psql -U enclave -P pager=off -c "SELECT seq, kind, ip, details->>'reason' AS reason FROM audit_event ORDER BY seq DESC LIMIT 6"
   ```

5. Another device at the same moment still has all its tries. Only a program on this PC can play that (a known limit): nobody from outside can name an address.

   ```powershell
   curl.exe -s http://localhost:5173/api/v1/auth/tries
   curl.exe -s -H "X-Forwarded-For: 203.0.113.9" http://localhost:5173/api/v1/auth/tries
   ```

6. End the lock, so that you do not have to wait:

   ```powershell
   docker compose exec postgres psql -U enclave -c "DELETE FROM ip_lockout"
   ```

7. A request of 50 MB. The answer is `too_large` and 413:

   ```powershell
   [IO.File]::WriteAllBytes("$env:TEMP\much.bin", (New-Object byte[] 50MB))
   curl.exe -s -w '  %{http_code}\n' -H "Content-Type: application/json" --data-binary "@$env:TEMP\much.bin" http://localhost:5173/api/v1/auth/password
   Remove-Item "$env:TEMP\much.bin"
   ```

8. Switch Redis off with `docker compose stop redis`, and do step 4 again. The numbers are the same, because they stand in PostgreSQL. This time the blocked try makes no entry: there is at most one in 24 hours. Then `docker compose start redis`, and step 6 ends the lock again.

9. Break your own function. In `next_lock` in `api/src/enclave/auth/limits.py`, change `LOCKS[1]` to `LOCKS[0]`, and save. Then do step 2 again. It ends with "2 things came out wrong", because the second lock is as short as the first one. This takes your change back:

   ```powershell
   git restore api/src/enclave/auth/limits.py
   ```

## Tests added

- **server (468 new, 1536 together):** two days of one address, without waiting; 50 tries at the same moment; every kind of "no" with the same answer and the same commands, also try number five, code number ten and the tripwire; an error in the middle, and a browser that goes away; ten wrong codes from ten addresses, and five more at the same moment; 200 addresses: 20 with entries, one joint entry, and no try gets lost; every text of every email, also your right password among ten wrong ones; who may name an address, with made-up lists; a request that is one byte too long, with and without its size; the function that deletes, called by a server that somebody has taken over; more than 10,000 old rows; each midnight of a year in every time zone; the try-it command, also with a broken rule.
- **Docker helpers (1 new, 71 together):** the server must have no open port.
- **Robot browser (1 new):** five wrong tries through the real Caddy lock one address, and another one still has five. Seen failing without the line in the `Caddyfile`.
- **186 rules were broken on purpose, one after another.** Three were not noticed at first: `delete_old_rows()` was tested with only one of its four tables, and nobody looked at its search path. Now every one of the 186 is noticed.
- **All server tests also ran two times on a PC that stands still:** every few seconds, all parts stopped for 2.5 seconds. Two tests expected a quick PC without a need, and are repaired. A third one measures a real promise, so it stays as it is: the health check answers within 3 seconds.

All commands are in `README.md` under "All checks".

## Skills

| Skill | One thing that it changed |
| --- | --- |
| superpowers:brainstorming | It asks for what the pictures need before how it is built. The sign-in page shows "5 attempts left" before the first try. So it needs a route that nobody had named: `GET /auth/tries` |
| software-design-philosophy | I compared two designs: each route decides what the log gets, or one function does it. With the first one, the rules about places, joint entries and equal work would stand in five places |
| clean-architecture | All rules stand in `limits.py`, without a database. So you could write your piece with simple tests, and a test goes through two days in a millisecond |
| data-intensive-systems | One command locks and reads the row of an address, also when it is new. With two commands, "read how often" and "write one more", 50 tries at once would all get through |
| production-readiness | Every table that a stranger can fill has an end, and a job that empties it |
| superpowers:writing-plans | The list "Review focus". It asked what happens when the clock of the PC was wrong: a lock would have lasted a year |
| clean-code | How a try changes the counts of the owner is a value of its own now (`WrongCodes.after`), because one function did three things. The review of the whole branch found no mistake in the logic |
| superpowers:executing-plans | A diary of my decisions. The next part comes from it |
| superpowers:test-driven-development | A test with a clock that steps back failed: one address was counted many times in the joint entry. Now the row remembers after which joint entry it was counted, and no clock is asked |
| superpowers:systematic-debugging | Three real mistakes, found by measuring. With my first ideas alone, all three would still be there. They are the first three points of the next part |
| superpowers:verification-before-completion | I ran the whole list "All checks" and not only the short one. So I saw 8 wrong types in the tests, which `mypy src` does not look at |

The review of the branch was done by the same Claude that wrote it.

## What is different from the plan

- **The tries are also decided one after the other, and they wait for that in the memory of the server.** The plan had a limit only for the counting. The first real run of the script found the gap: at the end, each try waited for the row of the owner and kept a connection. So 200 addresses took all ten connections, three quarters of the time. D39 says it now.
- **`delete_old_rows()` chooses the old rows only once, and never compares them one by one.** A test failed once and then passed four times. The cause: after a night with very many rows, PostgreSQL believed that the tables were nearly empty. Then it needed 19 seconds for 10,000 rows, and it deleted more than it should. After a real flood, the nightly job could have failed for ever.
- **The alert "A job did not work" can't get lost any more.** The first check of this branch on GitHub was red, although all tests were green on the PC. Only somebody who signs in there can read why. So I let GitHub run all tests again and again. After 61 green runs one was red, and this one could say why: each look of the worker for new emails is on its own, and a good look was faster than the note about a failed one. In the test that was only one line too many in the log. But in the same way, an alert about two failures in a row could get lost. This mistake is from feature 5. Now a failure is counted at the moment when it happens.
- **A lock can't be opened by a caller that forgets to ask.** The function that counts gives a locked address back as it is.
- **A lock counts only as long as its last try does.** With a clock that was 5 hours and 30 minutes ahead, a lock of 15 minutes would still have lasted nearly 6 hours.
- **Who has left the line of the passwords can't calculate any more.** So a later feature can't get around the line by mistake.
- **After the limit for the account, a wrong recovery code needs a place in the log too,** like a wrong password. Otherwise a thief with your password could fill the log with them.
- **The log takes only an address as an address.** `record_event` refuses every other text there, so no email address and no file name gets in this way.
- **The subjects of the emails stand in the past,** like "An address was locked". An email can come a day late, and then "is locked" would be wrong. And numbers have commas, so that no phone takes a long one for a number to call.
- **The script has three parts, and each has a small Enclave of its own.** So no part disturbs the next one.
- **The PC itself can also come over IPv6 (`::1`).** It is one of ours now, in `ip.py` and in the `Caddyfile`.

The decisions of the owner are D39 in `docs/spec/10-decisions.md`.

## After the test: a red check explains itself

Two small things came after your test of this feature, on the branch `fix/06-red-checks-explain-themselves`. Both are your decisions of 2027-01-02.

- **A red check on GitHub says which tests failed, and why.** The tests of the server, of the page and of the robot browser write a report now. When a check is red, its last step makes short notes from it (`docker/failed_tests.py`). They stand on the page of the run under "Annotations", and everybody can read them without an account.
- **No secret gets into a note.** Before anything else, the script hides every secret from the files in `secrets/`, also where only 8 signs of one are left. In a reason it also hides what looks like a key, a session, a hash, a recovery code or an email address. If it finds no secrets that it must hide, it makes no note at all.
- **The line "Lint" in `CLAUDE.md` is plain `mypy` now,** as on GitHub. So it also looks at the tests and the migrations.

You can try it without GitHub. This makes a test that fails with the real password of your building copy in its reason, and shows the note of it. In place of the password stands `***`:

```powershell
Set-Content api\tests\unit\test_red.py "def test_red() -> None:`n    assert open('/run/secrets/db_app_url').read() == 'nothing'"
docker compose exec -T api pytest -q tests/unit/test_red.py | Out-Null
docker compose exec -T api cat /tmp/pytest.xml | docker compose run --rm -T tools python /docker/failed_tests.py
Remove-Item api\tests\unit\test_red.py
```

18 new Docker helper tests (89 together) look after it. 48 rules were broken on purpose, one after another, and all were noticed. On GitHub, three trial branches were red on purpose, one for each kind of test.

| Skill | One thing that it changed |
| --- | --- |
| superpowers:test-driven-development | The examples in the tests are what the three programs really write. So I saw that pytest sometimes says only "collection failure", and that the real reason stands in other lines |
| clean-code | The secrets are hidden first, in one place and in the whole report. So no later line can forget it. And the review found a trap: a file that only contains an address somewhere would not have been hidden |
| superpowers:verification-before-completion | I measured the rule for "looks like a key" with 50,000 random keys of each kind. With my first rule, a part of every second key with a slash in it stayed visible |

## Open questions or follow-ups

All of them are in `docs/handover.md`.

- **Before anybody else can reach Enclave:** the country and Tor checks, with one switch "private or public".
- **Feature 7** adds the switches of the strict rules and the ban list, because both need a fresh passkey check. A wrong passkey counts as a try.
- **Feature 8** fills the device of an entry, and adds the search by device.
- **Feature 12** needs a larger limit for the pieces of a file.
- **Feature 17** shows the blocked tries in a chart. `login_attempt` has the numbers from now on.
- **Feature 18** must look at who tells the address when something else than Tailscale stands in front of Caddy. And the mail account needs room for about 300 emails a day.
- **The screens:** the sign-in page asks `GET /auth/tries` before the first try, and the search in the log should take an address with the brackets of an email too.
