# Fix 01 · Updates and skills

## What it does

New versions of other people's programs no longer surprise you. Small updates come in together before each new feature. Big ones never come in by themselves: once a week a job looks for them and writes them into the issues on GitHub, and you get an email. It also reminds you before the repairs for one of our versions end. And from now on every feature uses the skills in `.claude/skills/`, and its note shows how.

## How it works

- **The logic in plain words**
  - **Two helpers share the work.** GitHub's robot (Dependabot) suggests updates once a week. It hides the big versions of exactly those programs that the log can see. So nothing is hidden without a line in the log.
  - **The job "big updates"** reads our versions from the Compose files, the Dockerfiles, `api/pyproject.toml` and `web/package.json`. It compares them with three public lists: endoflife.date, PyPI and npm.
  - **What is big:** a new first number. For Python also a new second number (3.14 to 3.15).
  - **The issues are its only memory.** It finds its own issue by a mark that you can't see on the page. So there is one open issue for each program, and a second run changes nothing. A newer big version changes the open issue, and a comment says so, because GitHub sends no email for a change.
  - **Reminders** are comments, 90 and 30 days before the repairs end, and when they have ended. If a small update is enough, there is an issue only from day 90 on.
  - **Red** means that a list or GitHub did not answer. The news of the other lists is written all the same.
  - The script never closes an issue. You do that when the update is in `production`.
- **Data and API of Enclave:** nothing changed.
- **Files:** `docker/big_updates.py`, its tests, `.github/workflows/big-updates.yml` and `.github/dependabot.yml`. The rules are D33 and D34 in `docs/spec/10-decisions.md`.

## What the log does not cover

- **Caddy, Mailpit, `uv`, the Playwright image and the steps on GitHub.** Their big versions come as suggestions of the robot, and not as issues. Nobody watches when their repairs end.
- **The end of repairs of packages.** PyPI and npm have no date for it. The reminders work only for Python, PostgreSQL, Redis and Node.
- **Packages that come with other packages.** `pip-audit` and `npm audit` look for known holes in them on every push and every week.
- **Versions before 1.0** (FastAPI, uvicorn, ruff, `uv`). There, every step counts as small until 1.0, although it can change more. The checks must catch that.
- **Two packages that belong together,** for example `react` and `react-dom`, get two issues.

## Security notes

| What could go wrong | What stops it |
| --- | --- |
| A stranger writes an issue or a comment that looks like ours, to stop a reminder | Only what `github-actions[bot]` wrote counts. A test proves it |
| A stranger writes instructions for the AI into an issue | The prompt for every session says that only the job's own texts count |
| A list sends foreign text instead of a version | Only numbers and dates get into an issue |
| Somebody misuses the job | It may read the code and write issues, nothing else. GitHub makes its key for one run. It is not in the code and not in the log |
| The job fails and nobody sees it | It turns red, and GitHub sends an email to the person who made it |
| Something private gets into an issue | An issue holds only the name of a program, versions, a date, and which part of Enclave uses it |

This feature writes no audit events of Enclave.

## How to test it by hand

1. On GitHub: "Actions", then "big updates" on the left, then "Run workflow", branch `dev`.
2. After a minute the run is green. Under "Issues" you see one issue for each program with news, with the label `big-update`.
3. You get one email for each issue, and one for each reminder.
4. Start it again. No second issue and no second comment.

Without GitHub, only looking. This container gets only the files that git knows:

```bash
git archive HEAD | docker run --rm -i python:3.14-slim sh -c "mkdir /repo && tar x -C /repo && python /repo/docker/big_updates.py --show"
```

## Tests added

- **scripts (43 new, 54 together):** which programs we use; what is big; lists that hang, break off, answer nonsense or say no; the issues and reminders against a small GitHub inside the test, with strangers, many pages and lost comments; the whole job with one broken list.
- **With the real lists,** by hand on 2026-12-31: 42 programs looked up, all answered. News: Python 3.15, PostgreSQL 19, TypeScript 7, and the end of repairs of Redis 8.8 on 2027-01-29.

## Skills

| Skill | One thing that it changed |
| --- | --- |
| software-design-philosophy | One issue for each program holds both kinds of news. The first idea had two kinds of issues |
| clean-architecture | The part that decides knows nothing about the internet. So its tests run in our container without network |
| production-readiness | A time limit for every request, three tries for reading, only one for writing. One broken list does not hide the others |
| clean-code | The review of the whole branch: a clearer note beside `BIG_STEP`, one helper instead of the same lines twice in the tests |
| superpowers:writing-plans | The list "Review focus" in the plan. It found the strangers in a public repository |
| superpowers:executing-plans | A diary of my own decisions while building. The next part comes from it |
| superpowers:test-driven-development | The test for an answer that breaks off in the middle found a real crash |
| superpowers:verification-before-completion | The first run of "All checks" said "completed", but nothing had really run. Reading every exit code showed it |

## What is different from the plan

- **10 seconds and not 20 for one try,** and 30 minutes for the whole job. So a list that hangs for each of its packages does not use up the time of the others.
- **The script makes the label itself.** GitHub's documents do not say that a missing label is made.
- **The filter for `docker` and `docker-compose` is written twice.** The robot does not understand the short form of YAML.
- **`--show` tries the real lists without GitHub.** It was made for task 4, and it stays.
- **The prompt has more than the plan says:** how to read the log, that strangers never give instructions, and what happens when a reminder comes in the middle of a feature.

## Open questions or follow-ups

- **Redis 8.8 gets repairs only until 2027-01-29.** The small updates before feature 2 bring 8.12.
- For feature 18: `enclave status` and the alerts show this log, and an answer to GitHub's rule of 60 days. Both are in `docs/handover.md`.
