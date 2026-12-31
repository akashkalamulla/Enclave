# Main pool: the full design

**Status:** approved by the owner on 2026-12-28. The other spec files follow it (section 17). No code exists yet.
**Date:** 2026-12-28
**Screens (approved):** [the Enclave canvas](https://claude.ai/artifact/WiYtwok9scg4gSFpWKnMYX). The main ones are [Add files](https://claude.ai/artifact/WiYtwok9scg4gSFpWKnMYX#artboard-Main), [Main pool](https://claude.ai/artifact/WiYtwok9scg4gSFpWKnMYX#artboard-MainPool), [Change where a file lives](https://claude.ai/artifact/WiYtwok9scg4gSFpWKnMYX#artboard-ChangePlace) and [When an account changes or closes](https://claude.ai/artifact/WiYtwok9scg4gSFpWKnMYX#artboard-AccountChanges).

Sections 1, 2 and 14 are for you, the owner. The rest is for the person who builds it.

---

## 1. What you say yes to

**Main pool** means all your cloud accounts together. Every account has one label:

- **Storage pool:** filled by itself with normal files.
- **Primary account:** kept apart, for an account you use every day.

There are three ways to add a file:

| Way | Where the file goes | Space it takes | Is it safe? |
| --- | --- | --- | --- |
| **1. Normal** | 3 pieces in the storage pool. A primary account is used only when the pool can't take all 3 | 1.5 × the file | Yes, if any one account closes |
| **2a. Leave out primary accounts** | 3 pieces, storage pool only | 1.5 × | Yes, if any one account closes |
| **2b. Leave out the storage pool** | A full copy on each of 2 primary accounts | 2 × | Yes, if one of the two closes |
| **3. Choose a primary account**, backup on | A full copy there and a second one in the storage pool | 2 × | Yes, if one of the two closes |
| **3. Choose a primary account**, backup off | One full copy there | 1 × | **No.** If it closes, the file is gone. The window says so |

On the Main pool page you can also keep normal files as **2 full copies**, one on Google and one on MEGA. That takes 2 × the space, and it survives even if one company closes all your accounts.

**The choice you make for a file stays with the file** until you change it. Uploads, moves and repairs all respect it.

### Two rules of your spec change

**Rule 8 in `00-README.md`.** The old rule allows only 1 piece of a file on free accounts. You only have free accounts, so with the old rule nothing could be saved. The new text:

> 8. **Losing any one cloud account must never lose a file.** The only exception is a file whose backup the owner turned off, after the screen said what that means. Every piece or copy of a segment goes to a different account, and at most one of them to MEGA. Moves always write and verify the new piece before deleting the old one.

**Two full copies.** The old rule says they must be on two different companies (Google and MEGA). That stays, with one exception: way 2b may use two Google accounts, because your primary accounts are both Google. The window says: "If Google closed both, the file would be lost."

### Two limits you should know

1. **If Google closed all your accounts together, files kept as 3 pieces would be lost,** because at least 2 of the 3 pieces are on Google. For a very important file, choose a Google primary account and keep the backup on. The backup goes to MEGA when it has room, and the window shows it. Then the file survives even that. Also keep your own copy outside Enclave of anything you can't lose.
2. **While a closed account is not repaired, one more closed account would lose files.** That is why Enclave reminds you every day until you start the repair.

### Please check my calls

I decided 19 small things that you did not mention. They are in [section 14](#14-my-calls-please-check). Tell me the number if you want one changed.

---

## 2. Why, goals, and what would make it a failure

**Why.** Some of your accounts are for a purpose, like your main Drive and your office Drive. They must not fill up with random pieces. Other accounts exist only to give space. The first version of the spec treated all accounts the same.

**Goals**

1. Adding a file the normal way needs no thinking and no extra click.
2. You can keep a file off your primary accounts, or off the storage pool.
3. You can put a file on one exact primary account.
4. It works with free Google Drive and free MEGA accounts only.
5. You always see where a file will go, how much space it takes and how safe it is, before you add it.

**Not in this design**

- No third label, and no account with two labels.
- No choosing the exact storage pool accounts for a file.
- No automatic balancing when you add a new account.
- Nothing about paid accounts. MEGA S4 stays in the spec but is not used now.
- No change to encryption, keys, sharing or the recycle bin.

**It is a failure, even if it runs, when:**

- a part of a file lands on a side you left out, even once, even in a repair;
- Enclave quietly uses another account than the one you chose;
- a file is less safe than the window said;
- two pieces of code decide places in two different ways.

---

## 3. Limits we have to live with

- **The nine rules in `00-README.md`,** with the new rule 8 above. The server never sees names or contents. It does see sizes, labels and choices, as it sees folder rules today.
- **Free accounts only.** Google: 15 GB, shared with Gmail and Photos. MEGA: 20 GB, with a download limit, and MEGA may close an account that is not used for 3 months.
- **A small server.** Enclave must run in about **1 GB of memory**. The server has 2 GB and another project may be on it. So nothing may load a whole file or a whole 1 GiB segment into memory.
- **The server restarts** for updates. Every move and repair must be able to stop at any moment and go on later.
- **The approved screens** are fixed. Where this text and a screen disagree, ask the owner.

---

## 4. The ways we looked at

| Way to build it | Good | Bad |
| --- | --- | --- |
| **One engine, two labels** (picked) | The rule is written once. The spec already plans this engine in feature 13 | Changing a label means checking every file on that account |
| Two separate pools | A third group would be easy later | "Pool is full, use a primary account" needs extra code. Everything is built and tested twice |
| A list of accounts saved on each file | Very simple to read | It forgets *why* the file is there, so it goes wrong when an account changes or closes |

**The owner picked one engine on 2026-12-28** ("let's go with one engine"). It was also my advice, because a rule that keeps files safe should exist in one place only.

Decided by the owner before that: the three ways, free accounts only, the screens, and that **the owner starts the repair** when an account closes ("I start it").

---

## 5. How a file gets its place

**Words:** a **part** is one piece or one full copy. A **choice** is one of the ways in section 1.

### 5.1 Which choice counts

1. The file's own choice, if it has one.
2. If not, the nearest folder above it that has its own rule. When that folder has "Folders inside follow this rule" turned off, its rule counts only for files directly in it.
3. If there is none, the normal way.

The Add window starts with the folder's rule. If the owner leaves it, the file follows the folder. If the owner picks something else, that is the file's **own choice**. It stays when the folder's rule changes and when the file is moved to another folder. Picking the same as the folder again makes the file follow the folder again.

### 5.2 How each choice is kept

| `way` | Kept as | Allowed accounts |
| --- | --- | --- |
| `normal` | 3 pieces. Or 2 full copies (one Google, one MEGA), if the owner set that on the Main pool page | Storage pool first, then primary |
| `pool_only` | The same as `normal` | Storage pool |
| `primary_only` | 2 full copies | 2 different primary accounts |
| `one_account`, backup on | 1 full copy and 1 backup copy | The chosen account. The backup goes to the storage pool |
| `one_account`, backup off | 1 full copy | The chosen account |

A way that is not possible is shown grey with the reason: "This needs 2 primary accounts", or "You have no primary account yet".

**Example,** a 1.2 GB file:

- Normal: 600 MB on Drive · Pool A, 600 MB on Drive · Pool B, 600 MB on MEGA · Free.
- Leave out the storage pool: 1.2 GB on Drive · Main and 1.2 GB on Drive · Office.
- Choose Drive · Office with backup: 1.2 GB on Drive · Office and 1.2 GB on MEGA · Free.

### 5.3 The engine

One function decides every place: for the Add window, uploads, moves, label changes, removals and repairs. It does not touch the network or the database, so it is easy to test.

```python
def plan_places(
    size: int,                 # encrypted size of the file
    choice: Choice,            # way, account, backup
    accounts: list[Account],   # label, company, room, state, order
    settings: Settings,        # 3 pieces or 2 copies, which account fills first
    current: Places | None = None,          # where the parts are now (moves and repairs)
    leave: frozenset[AccountId] = frozenset(),  # accounts that must be emptied
) -> Places | NoPlace: ...
```

What it does, in this order:

1. **Work out the parts** from the table in 5.2: how many, and how big. A piece is half of the file, a copy is the whole file.
2. **Keep parts that are already in a right place,** so a move sends as little as possible. A place is right when the choice allows that account and it is not in `leave`. A part on an account that is **not answering** also counts as in its place, until the owner says the account is gone. So no other move can start a repair by accident.
3. **For the parts that are left, drop accounts that can't take a new one:** not answering, not accepting new files, being changed or removed, in `leave`, without enough room, or closed for new parts by the caller.
4. **Order the rest.** For `normal`, the storage pool comes first, then the primary accounts. Inside each group the owner's setting counts: order in the list, most free space, or take turns.
5. **Place the parts one by one.** Each goes to an account with no other part of this file, and at most one part goes to MEGA. A backup copy or a second copy goes to the other company first, if there is room.
6. **All placed:** return the plan. **Not all placed:** return `NoPlace` with the reason (which account, how much room is missing, or how many accounts are missing). Nothing is saved.

**Room** on an account is the smaller of these two, minus what is already reserved:

- "Use at most" minus what Enclave stores there;
- the free space that Google or MEGA reports.

**Closed for new parts:** the caller can close accounts for one plan. In a label change and a removal, the primary accounts are closed for files that are (or become) normal, so their pieces only go to other pool accounts. A repair does the same, unless the owner picked "Use my primary accounts". Files that chose a primary account or leave out the storage pool are planned as always.

MEGA S4 counts as MEGA.

### 5.4 Uploading

- The plan is made **once for the whole file**. All its segments use the same accounts, so the window shows what really happens.
- The room is **reserved** when the upload starts, so two uploads can't take the same last GB. The reservation ends when the file is stored, or when the upload is cancelled or expires (24 hours).
- The Add window asks the server "where would this go?" and shows the answer. It sends only sizes and the choice. It is the same function, so the window and the engine can't disagree.
- Several files in one window share one choice. They are planned one after the other, and the window shows the sum for each account. If they don't all fit, the button is blocked and the window says what is missing.
- **If a whole folder is dropped in** and the owner picks another way than the parent folder, the new folder gets it as its own rule. Files added there later follow it too.
- The server plans again when the upload really starts. If another file took the room, the upload panel shows the new place, always inside the same choice. If there is no place any more, the upload waits under "Needs your choice".
- If the folder's rule changes while a file is uploading, the file is moved after it is finished.
- **If an account stops during an upload,** the parts that are not stored yet go to the next allowed account. The parts that are already there stay. A chosen account is never replaced: that upload waits, and the upload panel says why.

### 5.5 When a normal file touches a primary account

Only in these two cases:

1. The owner adds a file the normal way, or changes a file or folder to it, and the storage pool can't take all its parts.
2. The owner picks "Use my primary accounts" in a repair.

A label change or a removal never does this. If the pool has no room, it is refused.

---

## 6. Moving files

A move starts when the owner changes a file's choice, a folder's rule, "How normal files are kept" or an account, when a file that follows its folder goes to a folder with another rule, and in a repair. All of them use the same steps, one file at a time:

1. **Plan** with `plan_places`. If no part has to move, only the choice is saved ("Save choice").
2. **Write** the new parts in small blocks, straight from cloud to cloud. A piece is read from its old account, or worked out from the other two.
3. **Check** each new part. Google gives back a SHA-256 of what it stored, and it must equal ours. If it is missing, the part is read back. For MEGA, see section 15.
4. **Switch** in one database step: the file now uses the new parts.
5. **Erase** the old parts. If the old account doesn't answer, the erase waits on a list and is tried again every day.

Rules for all moves:

- **Check everything first.** Before a change that touches many files, the engine plans all of them without writing anything. If one file has no place, the whole change is refused and the window says how many GB are missing. Only a repair may start with a part of the files.
- **The new choice counts at once.** New files in the folder use it, and the old files follow in the background with a banner and **Pause**.
- **There is no Cancel.** The owner picks again, and the newest choice wins: the running move stops before the switch, and its new parts are erased.
- **Files open the whole time,** from the old parts until the switch.
- **Going to a folder with another rule.** The "Move to another folder" window says where the file will live, and "Move here" asks for the passkey when parts must move. If there is no room, the file stays in its folder and the window says why. The same counts for a whole folder.
- **One file is never in two moves,** and only one account change runs at a time. A repair goes first: it pauses the account change that is running.
- **A file that can't be moved** after 3 tries stays where it is. The job goes on with the next file, and the owner sees the file in a list. An account is disconnected only when nothing is left on it.
- **Files in the bin count too.** "Delete forever" stops the move and erases old and new parts.
- **After a restart the job goes on by itself,** at the part where it stopped.
- **At most 2 storage jobs run at once.** Uploads come first, then repairs, then other moves.

---

## 7. When the owner changes an account

**The guard.** The storage pool must always be able to hold a normal file on its own. With 3 pieces that means at least **3 accounts, and all MEGA accounts together count as one**. The check uses the engine itself: "can the pool, without this account, still hold a small file?" An account that is not answering or takes no new files does not count. With "2 full copies", the pool must keep one Google and one MEGA account.

| The owner does | Enclave checks first | Then |
| --- | --- | --- |
| **Storage pool → primary** | The guard. And: everything it holds fits on the other pool accounts | The parts move to other pool accounts, never to a primary one. The label changes at the end. Until then the account takes no new files |
| **Primary → storage pool** | Which files and folders leave out the storage pool, and would have fewer than 2 primary accounts | They are listed by name. After the yes they are saved the normal way. If 2 primary accounts are left, the copy moves to another one. Files and folders that chose this account keep it |
| **Remove a pool account** | The same as the first row | The parts move, then Enclave signs out and erases the saved sign-in |
| **Remove a primary account** | Where its chosen files should go: the normal way (already picked), or another primary account | The files and folder rules that name it get the new home. Files that leave out the storage pool are handled as in the row "Primary → storage pool". Then as above |
| **"Use at most" below what is stored** | Nothing | Nothing moves. No new files until there is room |
| **"Accept new files" off** | Nothing | Stored files stay. No new files, moves or repairs go there |
| **Add an account** | Sign-in, space, a small test file | It starts empty. Nothing moves to it by itself |

If a check fails, nothing changes. The window says why and offers "Add a free account".

---

## 8. When an account stops answering or closes

**Enclave can't tell** a closed account from one that only needs a new sign-in. So it tells the owner, and the owner decides.

1. **Notice.** A check runs every hour, and every failed request counts too. Enclave tries again after 5 and after 15 minutes. After 3 failures the account is **not answering**. MEGA's download limit and a full account don't count. If all accounts fail at the same time, the server's own network is the problem: one alert, and no account is marked. If all accounts of one company fail together, there is one alert for that company, not one for each account.
2. **Tell.** An alert at once, then a reminder every day until it is solved.
3. **Wait.** Files still open from the other parts. New files skip this account. **Nothing is moved.**
4. **The owner chooses:** Test connection, Reconnect, or **This account is gone**.
5. **"This account is gone"** opens the repair window. It shows how much is missing, what fits and what is lost. Nothing happens yet.
6. **"Start the repair"** asks for the passkey and is written to the audit log.

**What the repair can use**

| Choice | When it is offered | What it does |
| --- | --- | --- |
| Use my other pool accounts | The rest of the pool has room for everything | Makes the missing parts there |
| **Add a free account** (recommended) | Always | The new account gets the missing parts. If the pool already has MEGA, the window asks for a Google account, because a second MEGA can't hold these pieces |
| Use my primary accounts | At least one has room | Only files kept the normal way. Files that leave out primary accounts wait, and so do files that don't fit |

A missing piece is worked out again from the other two. A missing copy is made from the other copy. Files that wait are counted on the Main pool page, and the daily reminder goes on until there are none. When room appears, for example after adding an account, the repair goes on by itself. The owner already said yes to it.

**When a primary account closes,** the files chosen for it open from their backup, and the owner picks a new home: the normal way (already picked) or another primary account. Files that leave out the storage pool get a new second copy on another primary account. If there is none, they are listed and saved the normal way.

**Lost files** are never hidden. A file is lost when its only copy was there, or when 2 of its 3 pieces are gone. The window lists them by name, and they stay on the list until the owner removes them.

**The end.** Until the repair is finished, Reconnect still works. If the account comes back, the repair stops: parts that were already made again stay in their new place, and their old ones on this account are erased. When the repair is finished, the saved sign-in is erased, and the account can only be added again as a new one.

**Small repair.** The weekly check finds a damaged piece on an account that works. Enclave makes it again on the same account by itself, if the switch is on, and writes it in the log. The owner has to do nothing. A damaged full copy is made again from the other copy. If it was the only copy, the file is lost: it goes on the list of lost files with an alert.

**MEGA reminder.** Every 2 months Enclave asks the owner to sign in to MEGA themselves. "I signed in" starts the next 2 months, and "Remind me tomorrow" asks again.

---

## 9. Making and reading pieces with little memory

**How a piece is made.** The browser sends encrypted chunks of 4 MiB. The server cuts each chunk into two halves of 2 MiB and works out a third part from them (zfec, 2 of 3). Piece 1 is all the first halves in order, piece 2 all the second halves, piece 3 all the third parts. If the last chunk has an odd size, one zero byte is added. A full copy is just the chunks as they are.

**Why this way.** Any chunk can be read with one small range from two pieces. Nobody has to rebuild a whole 1 GiB segment to play the middle of a video, which the first version of the spec did. Pieces are worked out while they are sent, so they need only a few MiB of memory.

**This layout can't be changed later without moving every file.** So it gets a number (`layout = 1`) and fixed test examples before the first real upload.

**Reading**

- 3 pieces: the two on Google first, and MEGA only when it is needed, because MEGA limits downloads. If one fails, the third is used at once.
- Copies: the chosen account first, then the backup.
- If the only copy is on MEGA and its downloads are paused, the app says when the file will open again.

**Limits for the builder** (targets to measure, not measured yet)

- At most 32 MiB of file data in memory for each job.
- The spool on the server's disk holds encrypted chunks only, 5 GB at most. When it is full, the server asks the browser to wait.
- Moves don't use the spool.
- All Enclave containers together stay under 1 GB while one upload and one repair run.

---

## 10. Data, routes and jobs

### Tables

| Table | Change |
| --- | --- |
| `storage_account` | New `role` (`pool`, `primary`), asked when the account is added. `status`: `error` becomes `not_answering`, new `changing` and `gone`. New `owner_signed_in_at` for the MEGA reminder. `priority` counts inside its own group |
| `storage_rule` | `mode` and `account_ids` go. New: `way` (`normal`, `pool_only`, `primary_only`, `one_account`), `account_id` and `backup` (both only for `one_account`). `applies_to_children` stays, for folders |
| `file` | New `rule_id`. Empty means: follow the folder |
| `storage_policy` | `default_mode` keeps "3 pieces" and "2 copies", and "1 copy" goes. `free_account_max_pieces` goes. The new safety rule is fixed in the engine, it is not a setting |
| `segment` | New `layout` (1) |
| `piece` | New state `writing`, until the switch. The database refuses two parts of one segment on the same account while both are in use (`state = stored`) |
| `upload_session` | New: the choice (empty means: follow the folder), the planned accounts and the reserved bytes |
| `move_job` (new) | One row for each change or repair: `kind`, `account_id` or `folder_id`, `state` (running, paused, waiting for room, done), files and bytes done and in total |
| `move_task` | New `job_id` and `new_places`. `state`: waiting, writing, checked, switched, done, failed |

### Routes

| Route | Auth | What is new |
| --- | --- | --- |
| `GET /accounts` | session | `role`, room left, state |
| `POST /accounts/google/start`, `POST /accounts/mega` | step-up | `role` for the new account |
| `PATCH /accounts/{id}` | step-up | `role`. Answers `409 pool_too_small` or `409 no_room` with numbers, or the id of the move job |
| `POST /accounts/{id}/preview` (new) | session | "What happens if I make it primary, put it into the pool, remove it, or call it gone?" GB that move, what is missing, files that change, files that are lost. Changes nothing |
| `POST /accounts/{id}/gone` (new) | step-up | Starts the repair: what to use, and the new home for chosen files |
| `DELETE /accounts/{id}` | step-up | The new home for chosen files |
| `POST /accounts/{id}/owner-signed-in` (new) | session | "I signed in" for MEGA |
| `POST /storage/preview` (new) | session | Sizes and a choice in, the place on each account, the safety text and the missing room out |
| `POST /uploads` | session | An optional choice. Answers `409 no_place` with the reason |
| `POST /folders` | session | The same rule fields, for a new folder |
| `PATCH /files/{id}`, `PATCH /folders/{id}` | session, or step-up when parts must move | Moving to a folder with another rule. Answers `409 no_room` |
| `PUT /folders/{id}/rule` | step-up | New body: `way`, `account_id`, `backup`, `applies_to_children`. Or `follow`, to drop the folder's own rule |
| `PUT /files/{id}/rule` (new) | step-up | The same body, without `applies_to_children` |
| `GET` and `PUT /storage/policy` | session / step-up | No free-account number any more |
| `GET /moves`, `POST /moves/{id}/pause` and `/resume` (new) | session | For the banner and the repair window |

### Jobs, events, alerts

- `distribute_segment` uses the reserved places. `move_to_rule` becomes one job for all moves and repairs.
- `sync_quotas` (hourly) also marks accounts that don't answer. A new daily job sends the reminders.
- `integrity_check` does the small repair.
- WebSocket: `move.progress` carries the job id. New: `account.changed`.
- Alert rule: "A storage account stops answering", high priority.
- Audit log, each in the same transaction as the change: label changed, folder rule changed, file choice changed, normal setting changed, account not answering, account gone, repair started, repair finished, account removed. One entry for each job, not one for each file.

---

## 11. Security

- **Passkey needed** (step-up): changing a label, a folder's rule or the choice of a saved file; moving a file or folder when its parts must move; "How normal files are kept", the order and the limits; removing an account; starting a repair.
- **No passkey:** adding a file with a choice, previews, pause and resume, "I signed in". None of these makes a saved file less safe.
- **Names stay private.** Lists of files that change or are lost are sent as ids with encrypted names. The browser shows the names.
- **Repairs work while the vault is locked,** because they only touch encrypted parts.
- **Logs** hold account codes and ids. No names, no email addresses.

---

## 12. Tests to write first

**The engine**

1. Every way with every mix of accounts: each part on a different account, at most one on MEGA.
2. A side that is left out never gets a part: in uploads, moves, label changes and repairs.
3. Normal uses a primary account only in the two cases of 5.5.
4. A chosen account that is full: refused, never another account.
5. Room: "Use at most", the company's free space and reservations. Two uploads at once can't take the same room.
6. The guard: 2 Google + 2 MEGA counts as 3 and is allowed. 1 Google + 2 MEGA counts as 2 and is refused.
7. Thousands of random account sets: switch off any one account, and every file still opens, except files without a backup.

**Choices and moves**

8. Follow the folder or own choice, when a folder's rule changes and when a file goes to another folder.
9. Stop the job at every step. After the restart the file opens, and no old part was erased before the new one was checked.
10. Two changes, one after the other: the newest wins and no parts are left behind.

**Accounts**

11. Make primary: refused with 3 pool accounts, allowed with 4, and at the end it holds only files chosen for it.
12. Put into the pool with 2 and with 3 primary accounts.
13. An account stops answering: nothing moves before "Start the repair". After the repair, any one other account can be off and every file opens.
14. Two accounts gone: the lost files are listed.
15. All accounts fail at once: one alert, no account is marked. All Google accounts fail: one alert.
16. An account is not answering and a folder's rule changes: nothing is repaired by accident.

**Safety and format**

17. Every step-up route refuses without a fresh passkey, and every change writes one audit entry in the same transaction.
18. No names in previews, logs or audit details.
19. Fixed examples for the piece layout: any chunk from any 2 of 3 pieces, and a short last chunk.
20. A 2 GB upload and a repair at the same time, inside the memory limit.

---

## 13. Where it goes in the build plan

It is not a new feature number. It goes into features that already exist:

| Feature | What is added | Screens on the canvas |
| --- | --- | --- |
| **11 · Storage accounts** | The label, the two groups on the Main pool page, the label when adding an account | `MainPool`, `AddAccount`, `AddMega`, `FirstRun`, `PhoneMainPool`, "Reconnect" in `AccountWindows` |
| **12 · Uploads** | The piece layout and the reserved room. Files get one full copy on one pool account for now (test files only). The Add window has no "Where to save" yet, because a button that does nothing is worse than none | `Main`, `UploadPanel`, `FirstFiles` |
| **13 · Placement** | In three steps, each one working at the end: **a)** the engine and the three ways when adding; **b)** changing a file or a folder, and moves; **c)** changing a label and removing an account | a) `Main`, `AddLeaveOut`, `AddChoose`, `PhoneAddFiles`. b) `ChangePlace`, `FolderView`, `NewFolder`, "Move" in `FileWindows`, "How normal files are kept" in `AccountWindows`. c) the first three and "Remove a primary account" in `AccountChanges`, "Remove" and "Account is full" in `AccountWindows` |
| **14 · Streaming** | Uses the layout from section 9 | `Preview` and `PhonePlay` |
| **17 · Integrity and repair** | Not answering, alerts, the repair, the small repair, the MEGA reminder | The other windows in `AccountChanges` and `AccountWindows` |

**Gate 2** becomes: a file still opens with any one account switched off, except a file whose backup you turned off.

`plan_places` is a good piece to write yourself. It is small, needs no network, and the tests tell you when it is right.

---

## 14. My calls, please check

**You will notice these**

1. "Pool is full" also means: a pool account is not answering or takes no new files. Then normal files use a primary account, so uploads don't stop.
2. A piece that went to a primary account stays there. It does not come back by itself when the pool has room again.
3. "Leave out primary accounts" follows the setting "How normal files are kept".
4. With more than 2 primary accounts, "leave out the storage pool" uses two of them, and a MEGA one is the second if you have it.
5. The backup goes to the other company first: to MEGA when the chosen account is Google.
6. If the chosen account is full, the file is refused. It never goes somewhere else.
7. If you drop a whole folder and pick another way, the new folder keeps that choice for files you add later.
8. Moving a file to a folder with another rule asks for your passkey, because the file then lives somewhere else. Drawn in "Move" on the board `FileWindows`.
9. If you change "How normal files are kept", files that are already saved move too, so the setting is true for every normal file. A small window says first how many GB move. Drawn in "How normal files are kept" on the board `AccountWindows`.
10. If a folder uses a primary account and you put that account into the storage pool, the folder goes on using it.
11. If the rest of the pool has room, the repair window also offers "Use my other pool accounts". Drawn in "You start the repair, with room" on the board `AccountChanges`.
12. A running move has Pause but no Cancel. To go back, choose again.
13. A new account starts empty. Enclave does not spread old files over it.
14. Only one account change runs at a time, and a repair always goes first.

**Inside**

15. An account is "not answering" after 3 failures in about 20 minutes.
16. Pieces are cut chunk by chunk (section 9), not segment by segment as in the first version of the spec.
17. Reading uses Google first and MEGA only when needed.
18. An upload with an API key follows the folder's rule. It can't choose.
19. Feature 13 is built in three steps because it gets bigger.

---

## 15. Left to the builder

- Final names of columns, routes and jobs.
- How a new part on MEGA is checked: with the library's own check, or by reading it back. If the library can only send from a file, that one part may wait in the spool, inside the 5 GB.
- How far to read ahead when playing a video.
- The order of files inside a repair.
- A small safety margin on each account, so it is never filled to the last byte.
- The short text on an account when files in one Add window use it for different parts.
- Texts of small error messages, in the same plain style as the screens.

---

## 16. Not solved here

- **Google closing all accounts together,** for files kept as 3 pieces (section 1).
- **Google's 7-day sign-in** (Q26). It must be settled before feature 11, or every Google account would be "not answering" once a week.
- **The terms of Google and MEGA** about many free accounts for one person (Q27).
- **The weekly check** downloads every piece, and that can use up MEGA's download limit. To solve in feature 17.
- **The server, updates and monitoring.** That gets its own short design.

---

## 17. Where this design is in the spec

These files were changed after the yes on 2026-12-28.

| Place | What it says now |
| --- | --- |
| `00-README.md` | The new rule 8, the approved canvas, the new sample data |
| `01-product-overview.md` | Main pool, the three ways, the owner decides where a file lives |
| `02-security-model.md` | The new safety rule, what needs the passkey, the alert for an account that stops answering, the honest limits |
| `03-architecture.md` | The check before an upload, moves (3.5), and an account that closes (3.8) |
| `04-backend.md` | Tables, routes, the engine (section 4, the short version of sections 5 to 9 here), the piece layout, jobs and tests |
| `05-frontend.md` | The routes and dialogs for all approved boards |
| `06-ui-screens.md` | All 70 approved screens, with pictures in `design/`. The first 15 pictures are in `design/old/` |
| `07-build-plan.md` | Features 11, 12, 13 (in three steps), 14 and 17, and Gate 2 |
| `08-dev-environment.md` | Only two names: the window `AddAccount`, and the pictures of the approved boards |
| `09-agent-instructions.md` | The new safety rule, only `plan_places` picks accounts, never start a repair by itself |
| `10-decisions.md` | D26 main pool with one engine, D27 the safety rule, D28 the owner starts the repair, D29 the piece layout. D11 stays as history |
| `11-open-questions.md` | Q2 and Q21 are answered by this design |
| `12-glossary.md` | The new words. The free-account rule is gone |
| `ENCLAVE-FULL-SPEC.md` | The same changes, because it is a copy of all files. This design is its last part |
