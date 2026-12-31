# Fix 01 · Updates and skills: the plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax.

**Status:** approved by the owner on 2026-12-31, with three changes: the robot hides only what the log can see, the try against the real lists runs in a throwaway container, and small updates also have a rhythm when no feature is being built.
**Branch:** `fix/01-updates-and-skills`, from `dev`

**Goal:** Small updates of other people's programs come in regularly. Big ones never come in by themselves, but the owner hears about them. And every feature uses the skills.

**Architecture:** The robot (Dependabot) gets a filter against big steps, but only for programs that the log can see. A script finds the big versions that this filter hides, and the end of repairs. It writes them into GitHub issues once a week. The issues are its only memory, there is no second place that can go wrong. The two rules are text in `CLAUDE.md`, `docs/spec/10-decisions.md` and `docs/prompts/backend.md`.

**Tech Stack:** Dependabot, GitHub Actions, Python 3.14 without any package, `unittest`

**Spec:** the owner's request of 2026-12-31. It becomes D33 and D34 in `docs/spec/10-decisions.md`.

## 1. What the owner gets

| When | What happens |
| --- | --- |
| Every week | The robot suggests small updates. A big version comes as a suggestion only when the log can't see the program: Caddy, Mailpit, `uv`, the Playwright image and the steps on GitHub |
| Every week | The job "big updates" looks at the public lists. News becomes an issue, assigned to the owner, and GitHub sends an email |
| 90 and 30 days before the repairs for our version end, and after the end | A comment in the issue, so one more email |
| A list does not answer | The job turns red. The news of the other lists is still written down |
| Before each new feature, and when a reminder arrives | All small updates together: checks, `dev`, the owner's test, `production`. When Enclave is live and no feature is being built, at least once a month |

What the job would write today (looked up on 2026-12-31):

| Program | Ours | Newest | Repairs for ours until | Issue |
| --- | --- | --- | --- | --- |
| PostgreSQL | 18.7 | 19 | 2030-11-14 | big |
| Python | 3.14.11 | 3.15 | 2030-10-31 | big |
| TypeScript | 6.0.3 | 7 | no list has a date | big |
| Redis | 8.8.6 | 8.12 | **2027-01-29** | a small update is enough, and the 30-day comment comes at once |

## 2. Skills

| Step | Skill | What it changed |
| --- | --- | --- |
| Plan | software-design-philosophy | One issue for each program holds both kinds of news, "new big version" and "repairs end". The first idea had two kinds of issues |
| Plan | clean-architecture | The part that decides knows nothing about GitHub or the internet. So the tests run in our container without network |
| Plan | production-readiness | Every request has a time limit. Reading is tried 3 times, writing only once. One broken list does not hide the others. The job does not start at a full hour, when everybody's jobs start |
| Plan | superpowers:writing-plans | The list "Review focus" below. It found the strangers in a public repository |

## Global constraints

- Permissions of the job: `contents: read` and `issues: write`, nothing else.
- Label `big-update`. One open issue for each program.
- A big step is the first number of a version. For Python it is also the second one.
- Reminders at 90 and 30 days, and when the repairs have ended. Also when a small update is enough.
- No answer from a list means red. Never "all fine" without an answer.
- The script never closes an issue. An issue stays open until its update is in production.
- Public repository: no names, no email addresses, nothing about the owner's PC, also not in the issues. The owner's GitHub name comes from GitHub (`GITHUB_REPOSITORY_OWNER`), not from the code.

## Review focus

Each line has its test in the task that is named.

1. A stranger writes an issue or a comment that looks like ours. It must not stop a reminder (task 3).
2. A list answers, but with nonsense or without our version. The job is red, not "fine" (task 2).
3. One list is down. The news of the others is still written, and the job is red (task 3).
4. The job runs twice in a row. No second issue and no second comment (task 3).
5. The update is in `dev` but not in production. The issue stays open and unchanged. And an issue that was closed too early comes again (task 3).

---

### Task 1: The robot hides the big versions that the log can see

**Files:** `.github/dependabot.yml`

- [x] **Step 1:** `ignore` with `update-types: ["version-update:semver-major"]`:
  - `uv` and `npm`: for `"*"`, because the log reads every direct package.
  - `docker` and `docker-compose`: for `python`, `postgres`, `redis` and `node`. `python` also gets `"version-update:semver-minor"`.
  - `github-actions`: nothing.

  So no big version is hidden without a line in the log. The weekly run, the 3 days and the groups stay.
- [x] **Step 2:** Commit. The proof comes in task 6: only GitHub can read this file, and only on `dev`.

### Task 2: Find the news

**Files:** create `docker/big_updates.py` and `docker/test_big_updates.py`

**Interfaces, produced:**

- `Program(source: "endoflife" | "pypi" | "npm", key: str, label: str, version: str, used_by: str)`
- `News(program: Program, newest: str, is_big: bool, repairs_end: date | None)`
- `our_programs(repo: Path) -> list[Program]`: images from the Compose files and the Dockerfiles, packages from `api/pyproject.toml` and `web/package.json`
- `look_up(program: Program, read_json: Callable[[str], Any], today: date) -> News`
- `read_json(url: str) -> Any`: 20 seconds limit, 3 tries with growing breaks, then `NoAnswer`

- [x] **Step 1: Write the tests, and see them fail**
  - `our_programs`: all four images and every direct package, with "which part uses it". Two files with different versions of one program: the older one counts. A missing image is an error that names it.
  - `look_up`: PostgreSQL 18.7 to 19 is big. Python 3.14 to 3.15 is big, 3.14.11 to 3.14.12 is not. Redis 8.8 to 8.12 is not big, and its repairs end on 2027-01-29. A release with a date in the future does not count. A version before 1.0 becomes big only with 1.0. A package has no date for the end of repairs.
  - Nonsense, an empty list, and a list without our version: `NoAnswer`, with the name of the program.
  - `read_json`, against a small server inside the test: two errors and then an answer works. Three errors, a 404, a server that hangs, and an answer that is not JSON: `NoAnswer`.
- [x] **Step 2:** Write the code, and see them pass: `docker compose run --rm tools python -m unittest discover -s /docker`
- [x] **Step 3:** Commit.

### Task 3: Write the news into the log

**Files:** the same two

**Interfaces, produced:**

- `GitHub(api: str, repository: str, token: str)` with `open_issues()`, `comments(number)`, `open(title, body, assignee)`, `change(number, title, body)`, `comment(number, body)`. It counts only what `github-actions[bot]` wrote, and it reads all pages.
- `write_down(news: News, github: GitHub, assignee: str, today: date) -> None`
- `main()`: ends with 1 if one list gave no answer. With `--show` it only prints, and it needs no GitHub.

- [x] **Step 1: Write the tests against a small GitHub inside the test, and see them fail**
  - A new big version opens an issue with label and assignee. The text says from, to, used by, and "repairs until". Without a date it says that no list has one.
  - The second run changes nothing. A newer big version changes the open issue, and a comment says so, because a change alone sends no email.
  - 91 days: nothing. 90, 30 and 0 days: one comment each, never two for the same step. A first run at 29 days writes only the 30-day comment. A new end date starts again.
  - Redis with a small update: an issue from day 90 on, and it says that a small update is enough.
  - The five lines of "Review focus".
- [x] **Step 2:** Write the code, and see them pass.
- [x] **Step 3:** Commit.

### Task 4: The weekly job

**Files:** create `.github/workflows/big-updates.yml`

- [x] **Step 1:** Monday 02:17 UTC, and by hand (`workflow_dispatch`). `ubuntu-26.04`, 10 minutes limit, never two runs at the same time. The checkout keeps no password. One step: `python3 docker/big_updates.py`. It runs with the Python of GitHub's machine, because the script needs no package. The token is the one that GitHub makes for this run. It ends with the run.
- [x] **Step 2:** Run the script with `--show` against the real lists. The container `tools` can't do that: it has no network. So take a throwaway container with network, and give it only the files that git knows (`git archive`), never `secrets/`. Expected: the four lines of section 1.
- [x] **Step 3:** Commit.

### Task 5: The two rules

**Files:** `docs/spec/10-decisions.md` (D33, D34), `CLAUDE.md`, `docs/prompts/backend.md`, `docs/handover.md`, `README.md`, and the note template in `docs/spec/07-build-plan.md`

- [x] **Step 1:** D33, updates: the filter, small ones on `fix/updates-YYYY-MM-DD` before each feature, when a reminder arrives in the log, and at least once a month when Enclave is live and no feature is being built, the Playwright pair, a red one stays out with a reason, the log, how an issue ends. Never write "closes #6" in a commit: GitHub would close the issue in `dev`, before production.
- [x] **Step 2:** D34, skills: the whole table, the superpowers skills, and the part "Skills". The note template in `07-build-plan.md` gets this part too.
- [x] **Step 3:** The short form of both in `CLAUDE.md`. The line about the skills goes away.
- [x] **Step 4:** `docs/prompts/backend.md`: small updates before a new feature, the skills at their steps, the part "Skills" in plan and note, close the issue after production.
- [x] **Step 5:** `docs/handover.md`, feature 18: `enclave status` and the alerts show open big updates and the end of repairs. And the weekly jobs stop after 60 days without activity.
- [x] **Step 6:** `README.md`: how updates come in, and how to start the job by hand.
- [x] **Step 7:** Commit.

### Task 6: Review, checks, dev, the owner's test

- [x] **Step 1:** `clean-code` as a review of the whole branch. Repair what it finds.
- [x] **Step 2:** Every command under "All checks" in `README.md` ends with 0.
- [x] **Step 3:** The note `docs/features/01-updates-and-skills.md`, with the part "Skills" and with what the log does not cover.

The next steps come after the last commit. They have no box, because git and GitHub show them:

- **Step 4:** Look through everything that goes out. Push the branch, green. Merge into `dev`, push, green.
- **Step 5:** Look at the robot's open suggestions, and tell the owner which ones to close.
- **Step 6:** The owner starts the job by hand, sees the issues and gets the email.
- **Step 7:** After the owner's yes: exactly this commit to `production`.
