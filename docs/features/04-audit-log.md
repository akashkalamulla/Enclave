# 04 · Audit log

## What it does

Everything that matters for your safety leaves one entry: a sign-in, a refused sign-in, the tripwire, a new password, signing out. Nobody can change or delete an entry, also not the server. A check calculates the whole log again and names the first entry that does not fit. There is no page yet: `python tests/try_it.py 4` shows it, and lets you change an entry yourself.

## How it works

- **The logic in plain words**
  - **Each entry holds the hash of the one before it,** like links of a chain. Who changes entry 5 changes its hash, and then entry 6 no longer fits. You wrote the function that walks along this chain (`first_broken` in `api/src/enclave/chain.py`).
  - **The newest number and its hash also stand in a place of their own,** `audit_head`. The chain alone does not notice when its last entries are missing.
  - **The numbers have no gap.** Who writes an entry first locks the one row of `audit_head`, and takes the next number. When the request is undone, the number is free again.
  - **An entry is saved together with what it tells about, or both are not.** When the entry can't be written, nobody is signed in and no password is changed.
  - **The entry is always the last step of a request.** So nobody else waits longer than needed, and two requests never wait for each other for ever. Every test of the server watches this by itself.
  - **The check goes in parts of 1000 entries.** The rest of the server goes on, and new entries in the meantime are no false alarm.
- **Data:** two new tables. `audit_event` has the entries; the server can only read and add. `audit_head` has one row. A guard (a trigger) in the database refuses UPDATE, DELETE and TRUNCATE for every role. The columns for IP, country and device are there and empty.
- **API:** 2 new routes, both only for who is signed in.

| Route | What it gives |
| --- | --- |
| `GET /audit` | The entries, the newest first, at most 100 at once. `before` turns the page, `group` is the tab (`sign_ins`, `blocked`, `keys_settings`), `since` is a time |
| `POST /audit/verify` | `ok`, how many entries are good, and the first number that does not fit |

- **Files:** `chain.py` (an entry and its hash, without database), `events.py` (the tables, the kinds, `record_event`), `audit.py` (the check and the two routes), the migration `0003_audit_log.py`.

**What the check says**

| What somebody did | The number |
| --- | --- |
| Changed entry 5, or removed it | 5 |
| Removed the newest entry, number 9 | 9 |
| Changed entry 5 and also calculated its hash again | 6 |
| Set `audit_head` back to 7, but left 8 and 9 | 8 |

**For the next features**

| You want to | Do this |
| --- | --- |
| Write an entry | `await record_event(session, Kind.SIGNED_OUT, Actor.OWNER)` as the very last command of the request. After it, nothing more goes to the database, or the test fails |
| Say more about it | `record_event(..., method=..., codes_left=9)`. Only a `StrEnum`, a whole number, yes or no, or a `UUID`. A plain text is refused |
| Add a new kind | One line in `Kind` in `events.py`, with its group and its result |
| Add a tab | One word in `Group` in `events.py`. The route takes it in by itself |
| Write an entry for a "no" | `record_event(...)` and then `raise Refused(...)`. `Denied` would undo the entry |
| Calculate the hash in another way | A new function `_format_2` beside `_format_1`, and the number in `FORMAT`. Never change `_format_1`: old entries need it for ever |
| Look at the log in a test | `whole_log(sql)` in `api/tests/audit_log.py`. It also checks the chain each time |

## Security notes

| What could go wrong | What stops it |
| --- | --- |
| A bug in the server changes old entries | The server has no right to do that, and the guard refuses it too |
| Somebody with the strong key of the migrations changes an entry | They must switch the guard off first. Then the check names the entry |
| Somebody removes the last entries | `audit_head` still knows the newest number |
| A file name or an email address gets in, and can never be removed | Plain text is refused while the server runs. The error does not repeat the text |
| The third wrong code takes longer, and a thief learns that the password was right | It is one entry like every other "no", only with another word. Measured: 84 to 87 ms for each "no" with the app, 146 to 147 ms with a recovery code |
| An action happens without an entry | Both are saved together. Tested for each place, by breaking the log just before |
| Somebody changed the log so that the page breaks | With most nonsense in an entry the page still opens, because its words are plain texts there. Not with all of it: see the known limits |

**The known limits**

- **Who controls the whole database can calculate the whole chain again,** with a new `audit_head`. Only the signed weekly copy of feature 17 will show that.
- The check names only the first break. A broken log stays broken.
- **Some nonsense in an entry gives an error 500 and no answer.** The check never says "fine" then. Known so far:
  - **An impossible time** (the year 20000, or before Christ), and **a number with 5,000 digits** in the details. `GET /audit` answers with the error as long as this entry is on that page. It also does when the entry is the first one of the next page, because the server reads one more than it shows. The check answers with the error too, and names no number.
  - **300 lists inside each other** in the details. Only the page with this entry gives the error. The check names the entry.
  - **The time `infinity`.** The page opens, and only the check gives the error.
  - All other pages still open: `before` with the number of this entry shows the older ones.
- Until feature 6, everybody who can reach the sign-in can make the log longer. Today that is only your PC.

## How to test it by hand

1. In `C:\Enclave`: `docker compose exec api python tests/try_it.py 4`. It needs no phone and about 3 minutes. It uses only the database `enclave_test`, and at the end it shows that your own `enclave` is the same as before.
2. At step 5 it prints commands for a second PowerShell window. You switch the guard off, change an entry, and press Enter in the first window. The check names your number.
3. Try to break it there. Start it again, and at step 5 take another number, or remove an entry: `docker compose exec postgres psql -U enclave -d enclave_test -c "DELETE FROM audit_event WHERE seq = 7"`.
4. `docker compose exec postgres psql -U enclave -c "\dp audit_event"` shows the rights in your own database: `enclave_app=ar` means add and read, and nothing else.

## Tests added

- **server (179 new, 475 together):** the hash against an example that was calculated outside of our code; each way to change or remove an entry; 50 entries at the same moment, 10 of them undone; each of the 22 ways to get an entry, once with a good log and once with a broken one; two requests that sign out the same session; 30 different requests at once; that no email address, password, code, key or cookie is in the log; a break at the border of two parts; pages while new entries arrive; the try-it command, where the made-up hands run exactly the commands that it prints.
- **50 rules were broken on purpose, one after another.** 49 were noticed. The last one makes no difference today: if the details come back from the database before the hash is calculated. The spec wants it, so it stays.

All commands are in `README.md` under "All checks".

## Skills

| Skill | One thing that it changed |
| --- | --- |
| data-intensive-systems | The next number comes from a locked row. A counter of the database skips a number when a request is undone, and then a gap would mean nothing |
| software-design-philosophy | The rule for the hash has one place, `chain.py`, and not a second one in the database. Group and result belong to the kind, so no caller can mix them up |
| clean-architecture | `chain.py` knows no database. So you could write your piece with simple tests |
| clean-code | In the code: the kind of each mistake is now a fixed word with a name, and no longer a text. In the review: the two last comparisons of the check say why they are there |
| superpowers:writing-plans | The list "Review focus". It asked about a time with zero microseconds: Python writes it shorter, and the hash would be another one |
| superpowers:executing-plans | A diary of my decisions while building. The next part comes from it |
| superpowers:test-driven-development | I look at each test while it fails. So I saw a weak one: it "changed" an entry to the value that it already had, and would never have tested anything |
| superpowers:verification-before-completion | I ran every command of this note and of the script in a real Windows PowerShell, and did not only look at them |

The review of the branch was done by the same Claude that wrote it.

## What is different from the plan

- **The page still opens after most changes by hand.** The plan did not think of it. So the words of an entry are plain texts in the answer. What still breaks the page is in the known limits above.
- **An unknown name in the question is refused (422).** With `groups=blocked` instead of `group=blocked`, you would see the whole log and believe that it is filtered.
- **`since` takes only the years 1970 to 9998.** At the very ends of the calendar, a time has no place in UTC, and that was an error 500.
- **The second of two sign-outs at the same moment also hears "done".** That browser is signed out, and that is what it wanted. Only the entry is not there twice.

The decisions of the owner are D37 in `docs/spec/10-decisions.md`.

## Open questions or follow-ups

All of them are in `docs/handover.md`.

- **Feature 6:** how long is the "period of time" for blocked requests, and what happens with an attacker who uses very many addresses?
- **Feature 6** also fills IP and country, and adds the search. **Feature 8** fills the device. **Features 12 and 16** add the tabs for files and sharing.
- **Feature 17** sends the signed copy every week. It must hold the newest number, and an error of the check counts as "broken".
- **Feature 18** needs a way back when the log is so damaged that nobody can sign in any more.
