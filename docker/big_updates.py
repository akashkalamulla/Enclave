"""Looks up big new versions of other people's programs, and until when ours still get repairs (D33).

GitHub runs it once a week (.github/workflows/big-updates.yml). The log is the issues with the label
"big-update", one open issue for each program. They are also its only memory. It never closes one: the owner
does that, when the update is in production. It ends with 1 when a list or GitHub did not answer.

It uses only what Python brings along, so GitHub's machine can run it as it is.
python docker/big_updates.py --show    only prints, and does not need GitHub
"""

import http.client
import itertools
import json
import os
import re
import sys
import time
import tomllib
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any
from urllib.request import Request

LISTS = {
    "endoflife": "https://endoflife.date/api/v1/products/{key}/",
    "pypi": "https://pypi.org/pypi/{key}/json",
    "npm": "https://registry.npmjs.org/{key}/latest",
}
IMAGES = {  # name of the image: name in the list, name for the owner, which part of Enclave uses it
    "python": ("python", "Python", "the server and the helper scripts"),
    "postgres": ("postgresql", "PostgreSQL", "the database"),
    "redis": ("redis", "Redis", "the short notes and the waiting jobs"),
    "node": ("nodejs", "Node", "the tools that build and test the page"),
}
# How many numbers of a version make a big step. 3.14 to 3.15 is one. For all others only the first number counts
BIG_STEP = {"python": 2}
IMAGE_FILES = (
    "compose.yaml",
    "compose.override.yaml",
    "compose.prod.yaml",
    "api/Dockerfile",
    "web/Dockerfile",
)
IMAGE_LINE = re.compile(r"^\s*(?:FROM|image:)\s+(\w+):(\d[\d.]*)", re.MULTILINE)

TIME_LIMIT = 10  # seconds for one try
BREAKS = (1, 3)  # seconds between the tries

LABEL = "big-update"
ROBOT = "github-actions[bot]"  # who writes when GitHub runs this script
REMINDERS = (0, 30, 90)  # days before the repairs end, the nearest first


class NoAnswer(Exception):
    """A list or GitHub did not answer, or the answer makes no sense."""


class _BadMoment(NoAnswer):
    """Another try may help."""


class _Refused(NoAnswer):
    """A clear no. Another try would not help."""

    def __init__(self, text: str, code: int) -> None:
        super().__init__(text)
        self.code = code


@dataclass(frozen=True)
class Program:
    source: str  # which of the LISTS
    key: str  # its name in that list
    label: str  # its name for the owner
    version: str
    used_by: str


@dataclass(frozen=True)
class News:
    program: Program
    newest: str
    is_big: bool
    repairs_end: date | None  # for our version. None when the list has no date


def our_programs(repo: Path) -> list[Program]:
    return [*_images(repo), *_python_packages(repo), *_page_packages(repo)]


def _images(repo: Path) -> list[Program]:
    lines = IMAGE_LINE.findall("\n".join((repo / name).read_text(encoding="utf-8") for name in IMAGE_FILES))
    programs = []
    for image, (key, label, used_by) in IMAGES.items():
        versions = [version for name, version in lines if name == image]
        if not versions:
            raise ValueError(f"no file uses the image {image}")
        programs.append(Program("endoflife", key, label, min(versions, key=numbers), used_by))
    return programs


def _python_packages(repo: Path) -> list[Program]:
    project = tomllib.loads((repo / "api/pyproject.toml").read_text(encoding="utf-8"))
    groups = {
        "the server": project["project"]["dependencies"],
        "the tools that test the server": project["dependency-groups"]["dev"],
    }
    programs = []
    for used_by, lines in groups.items():
        for line in lines:
            exact = re.fullmatch(r"([\w.-]+)(?:\[.*\])?==(\d[\d.]*)", line)
            if not exact:
                raise ValueError(f"no exact version: {line}")
            programs.append(Program("pypi", exact[1], exact[1], exact[2], used_by))
    return programs


def _page_packages(repo: Path) -> list[Program]:
    package = json.loads((repo / "web/package.json").read_text(encoding="utf-8"))
    groups = {
        "the page": package["dependencies"],
        "the tools that build and test the page": package["devDependencies"],
    }
    return [
        Program("npm", name, name, version, used_by)
        for used_by, versions in groups.items()
        for name, version in versions.items()
    ]


def numbers(version: str) -> tuple[int, ...]:
    """Makes (3, 14, 11) out of "3.14.11-slim", so that 8.12 is newer than 8.8."""
    start = re.match(r"\d+(\.\d+)*", version)
    if not start:
        raise ValueError(f"not a version: {version!r}")
    return tuple(int(number) for number in start[0].split("."))


def big_part(program: Program, version: str) -> str:
    """The part of a version that changes with a big step: "18", but "3.14" for Python."""
    return _text(numbers(version)[: BIG_STEP.get(program.key, 1)])


def _text(version: tuple[int, ...]) -> str:
    return ".".join(str(number) for number in version)


def look_up(program: Program, ask_list: Callable[[str], Any], today: date) -> News:
    address = LISTS[program.source].format(key=program.key)
    answer = ask_list(address)
    try:
        if program.source == "endoflife":
            newest, repairs_end = _from_endoflife(
                answer["result"]["releases"], numbers(program.version), today
            )
        else:
            version = answer["info"]["version"] if program.source == "pypi" else answer["version"]
            newest, repairs_end = numbers(version), None  # PyPI and npm have no date
        is_big = numbers(big_part(program, _text(newest))) > numbers(big_part(program, program.version))
    except (KeyError, TypeError, ValueError) as error:
        raise NoAnswer(f"{program.label}: the answer of {address} makes no sense ({error!r})") from error
    return News(program, _text(newest), is_big, repairs_end)


def _from_endoflife(
    releases: list[dict[str, Any]], ours: tuple[int, ...], today: date
) -> tuple[tuple[int, ...], date | None]:
    """The newest version, and the day when the repairs for our version end."""
    out_now = {
        numbers(row["name"]): row for row in releases if date.fromisoformat(row["releaseDate"]) <= today
    }
    our_row = next((row for name, row in out_now.items() if ours[: len(name)] == name), None)
    if not our_row:
        raise ValueError("our version is not in the list")
    if our_row["isEol"] and not our_row["eolFrom"]:
        raise ValueError("the repairs for our version have ended, but the list has no date")
    return max(out_now), date.fromisoformat(our_row["eolFrom"]) if our_row["eolFrom"] else None


def write_down(news: News, github: GitHub, assignee: str, today: date) -> None:
    """Brings the log up to date with the news about one program. A second run changes nothing."""
    reminder_mark = _due_reminder(news, today)
    if not news.is_big and not reminder_mark:
        return
    title, body = _title(news), _body(news)
    issue = github.open_issue(_issue_mark(news.program))
    if not issue:
        issue = github.add_issue(title, body, assignee)
    if issue.title != title:
        # The comment comes first: GitHub sends no email for a change, so a lost comment would be lost news
        github.add_comment(issue, f"This has changed: {title}")
    if (issue.title, issue.body) != (title, body):
        github.change_issue(issue, title, body)
    if reminder_mark and not any(reminder_mark in text for text in github.comments(issue)):
        github.add_comment(issue, f"{_reminder(news, today)}\n\n{reminder_mark}")


# The marks are invisible on the page. With them the script finds again what it wrote.


def _issue_mark(program: Program) -> str:
    return f"<!-- big-update: {program.source}/{program.key} -->"


def _due_reminder(news: News, today: date) -> str | None:
    """The mark of the reminder that is due. It stays the same until the next step, so none comes twice."""
    if not news.repairs_end:
        return None
    days = (news.repairs_end - today).days
    step = next((step for step in REMINDERS if days <= step), None)
    return None if step is None else f"<!-- reminder: {step} days before {news.repairs_end} -->"


def _title(news: News) -> str:
    program = news.program
    if news.is_big:
        return f"{program.label} {big_part(program, program.version)} → {big_part(program, news.newest)}"
    return f"{program.label}: repairs only until {news.repairs_end}"


def _body(news: News) -> str:
    program = news.program
    if news.is_big:
        first = "A new big version is out. It never comes in by itself."
        newest = big_part(program, news.newest)
        last = "We plan this update like a feature."
    else:
        first = "Our version gets repairs only until the day below."
        newest = news.newest
        last = "A small update is enough. It comes in with the next small updates."
    return f"""{first}

- From: {program.label} {program.version}
- To: {program.label} {newest}
- Used by: {program.used_by}
- Repairs for our version: {f"until {news.repairs_end}" if news.repairs_end else "the list has no date"}

{last} This issue stays open until the update is in production.

{_issue_mark(program)}"""


def _reminder(news: News, today: date) -> str:
    assert news.repairs_end
    ours, days = f"{news.program.label} {news.program.version}", (news.repairs_end - today).days
    if days <= 0:
        return f"The repairs for {ours} have ended on {news.repairs_end}. New holes in it stay open."
    return f"Reminder: the repairs for {ours} end on {news.repairs_end}. Days left: {days}."


@dataclass(frozen=True)
class Issue:
    number: int
    title: str
    body: str


class GitHub:
    """The issues of one repository.

    Everybody can write there, because it is public. So only what this script wrote itself counts.
    """

    def __init__(self, repository_url: str, token: str) -> None:
        self._url = repository_url
        self._headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}

    def open_issue(self, mark: str) -> Issue | None:
        rows = self._written_by_the_robot("/issues?state=open")
        return next((_issue(row) for row in rows if mark in row["body"]), None)

    def add_issue(self, title: str, body: str, assignee: str) -> Issue:
        self._make_the_label()
        content = {"title": title, "body": body, "labels": [LABEL], "assignees": [assignee]}
        return _issue(self._write("POST", "/issues", content))

    def change_issue(self, issue: Issue, title: str, body: str) -> None:
        self._write("PATCH", f"/issues/{issue.number}", {"title": title, "body": body})

    def comments(self, issue: Issue) -> list[str]:
        return [row["body"] for row in self._written_by_the_robot(f"/issues/{issue.number}/comments?")]

    def add_comment(self, issue: Issue, text: str) -> None:
        self._write("POST", f"/issues/{issue.number}/comments", {"body": text})

    def _make_the_label(self) -> None:
        try:
            self._write(
                "POST", "/labels", {"name": LABEL, "description": "Big updates, and the end of repairs (D33)"}
            )
        except _Refused as error:
            if error.code != 422:  # 422: it is there already
                raise

    def _written_by_the_robot(self, path: str) -> Iterator[dict[str, Any]]:
        for page in itertools.count(1):
            rows = read_json(f"{self._url}{path}&per_page=100&page={page}", self._headers)
            yield from (row for row in rows if row["user"]["login"] == ROBOT)
            if len(rows) < 100:
                return

    def _write(self, method: str, path: str, content: dict[str, Any]) -> Any:
        """Only one try. After a silent one nobody knows if it was written, and the next run looks first."""
        return _ask(Request(self._url + path, json.dumps(content).encode(), self._headers, method=method))


def _issue(row: dict[str, Any]) -> Issue:
    return Issue(row["number"], row["title"], row["body"])


def read_json(url: str, headers: dict[str, str] | None = None) -> Any:
    request = Request(url, headers=headers or {})
    for pause in BREAKS:
        try:
            return _ask(request)
        except _BadMoment:
            time.sleep(pause)
    return _ask(request)


def _ask(request: Request) -> Any:
    url = request.full_url
    request.add_header("User-Agent", "big-updates")
    try:
        with urllib.request.urlopen(request, timeout=TIME_LIMIT) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as error:
        error.close()
        if error.code == 429 or error.code >= 500:
            raise _BadMoment(f"{url} answers with the error {error.code}") from error
        raise _Refused(f"{url} answers with the error {error.code}", error.code) from error
    except (OSError, http.client.HTTPException) as error:
        raise _BadMoment(f"{url} does not answer ({error})") from error
    except ValueError as error:
        raise NoAnswer(f"{url} answers with something that is not JSON") from error


def main(arguments: list[str], repo: Path, today: date) -> int:
    write = _print_only if arguments == ["--show"] else _log_on_github(today)
    programs = our_programs(repo)
    silent = 0
    for program in programs:
        try:
            write(look_up(program, read_json, today))
        except NoAnswer as error:
            silent += 1
            print(f"::error::{error}")  # GitHub shows these lines on the page of the run
    print(f"Looked up {len(programs)} programs, {silent} without an answer.")
    return 1 if silent else 0


def _print_only(news: News) -> None:
    size = " (big)" if news.is_big else ""
    end = f"until {news.repairs_end}" if news.repairs_end else "without a date"
    print(f"{news.program.label} {news.program.version}: newest {news.newest}{size}, repairs {end}")


def _log_on_github(today: date) -> Callable[[News], None]:
    settings = os.environ
    github = GitHub(
        f"{settings['GITHUB_API_URL']}/repos/{settings['GITHUB_REPOSITORY']}", settings["GITHUB_TOKEN"]
    )
    assignee = settings["GITHUB_REPOSITORY_OWNER"]

    def write(news: News) -> None:
        _print_only(news)
        write_down(news, github, assignee, today)

    return write


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], Path(__file__).resolve().parent.parent, date.today()))
