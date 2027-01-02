"""Makes public notes on GitHub from the report of a red test run: what failed and why, but no secrets.

Without an account there, nobody can read the log of a check, but everybody can read its notes.
The report is JUnit XML. pytest, Vitest and Playwright can all write it.

docker compose exec -T api cat /tmp/pytest.xml | docker compose run --rm -T tools python /docker/failed_tests.py
"""

import re
import sys
import textwrap
from collections.abc import Iterable
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree
from xml.etree.ElementTree import Element

MOST_NOTES = 10  # GitHub shows no more from one step
LONGEST_NAME = 200
LONGEST_REASON = 1000

HIDDEN = "***"
PART = 8  # So many signs of a secret are enough to hide them: pytest cuts a long text in the middle
# What a test has just made stands in no file of ours. So a reason shows nothing that looks secret
LOOKS_SECRET = re.compile(
    r"""
    (?<![\w+/-])(?=[\w+/-]*[A-Z])(?=[\w+/-]*[0-9])[\w+/-]{22,}=*  # a key or a session
    | [0-9a-f]{22,}                                               # a hash
    | (?<![\w-])[0-9A-Z]{4}-[0-9A-Z]{4}(?![\w-])                  # a recovery code
    | (?<![\w.+-])[\w.+-]+@[\w.-]*[a-z]                           # an email address
    | \bb'(?:[^'\\]|\\[^x])*\\x(?:[^'\\]|\\.)*'                   # binary: it can be a key
    | \bb"(?:[^"\\]|\\[^x])*\\x(?:[^"\\]|\\.)*"
    """,
    re.VERBOSE | re.ASCII,
)

# pytest puts an E in front of each line of the reason. Its message can say less: "collection failure"
PYTEST_REASON = re.compile(r"^E {3}(.*)$", re.MULTILINE)
# The message of Playwright has no values. They stand below it, each in its own line
PLAYWRIGHT_VALUE = re.compile(r"^ +((?:Locator|Expected|Received)\b.*)$", re.MULTILINE)
# Only places in our own code. The others are in Python or in a package
OUR_PLACE = re.compile(r"(?:^|[ (]|/app/)((?:src|tests|alembic|e2e)/[^\s:()]+:\d+)", re.MULTILINE)


def notes(report: bytes, secrets: Iterable[str]) -> list[str]:
    """One line for each failed test, in the form that GitHub shows as a note. No report means no notes."""
    if not report.strip():
        return []
    tests = ElementTree.fromstring(report)
    _hide(tests, secrets)  # First of all, so nothing below can forget it
    failed = [
        (f"{test.get('classname')} {test.get('name')}".strip(), problem)
        for test in tests.iter("testcase")
        for problem in test
        if problem.tag in ("failure", "error")
    ]
    shown = failed if len(failed) <= MOST_NOTES else failed[: MOST_NOTES - 1]
    lines = [_note(name, _reason(problem), _places(problem)) for name, problem in shown]
    if others := [name for name, _ in failed[len(shown) :]]:
        lines.append(_note(f"{len(others)} more tests failed", "\n".join(others)))
    return lines


def secrets_in(folder: Path) -> list[str]:
    """The secrets in these files. In an address, only the password is one."""
    texts = [file.read_text().strip() for file in folder.iterdir() if file.suffix != ".md"]
    secrets = [secret for text in texts if (secret := _secret(text))]
    if not secrets:
        raise SystemExit(f"There is no secret in {folder}. So nothing can be hidden, and no note is made.")
    return secrets


def _secret(text: str) -> str | None:
    address = urlsplit(text)
    return address.password if address.netloc else text


def _hide(tests: Element, secrets: Iterable[str]) -> None:
    """Hides the secrets in the whole report, also where it has only a part of one."""
    parts = {secret[start : start + PART] for secret in secrets for start in range(len(secret) - PART + 1)}
    for element in tests.iter():
        element.text = _without(parts, element.text or "")
        for key, value in element.items():
            element.set(key, _without(parts, value))


def _without(parts: set[str], text: str) -> str:
    kept = []
    end = -1  # Where the last hidden piece ends
    for start, sign in enumerate(text):
        if text[start : start + PART] in parts:
            if start > end:
                kept.append(HIDDEN)
            end = start + PART
        if start >= end:
            kept.append(sign)
    return "".join(kept)


def _reason(problem: Element) -> str:
    message, below = problem.get("message", ""), problem.text or ""
    lines = PYTEST_REASON.findall(below) or [message, *PLAYWRIGHT_VALUE.findall(below)]
    return LOOKS_SECRET.sub(HIDDEN, textwrap.dedent("\n".join(lines)))


def _places(problem: Element) -> str:
    places = dict.fromkeys(OUR_PLACE.findall(problem.text or ""))  # Each one only once, in the same order
    return f"\nat {', '.join(places)}" if places else ""


def _note(name: str, reason: str, places: str = "") -> str:
    title = _escaped(_cut(name, LONGEST_NAME)).replace(":", "%3A").replace(",", "%2C")
    return f"::error title={title}::{_escaped(_cut(reason, LONGEST_REASON) + places)}"


def _cut(text: str, longest: int) -> str:
    return text if len(text) <= longest else f"{text[:longest]}..."


def _escaped(text: str) -> str:
    """A note is one line. Without this, a text with more lines could begin a new command for GitHub."""
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


if __name__ == "__main__":
    for note in notes(sys.stdin.buffer.read(), secrets_in(Path("/secrets"))):
        print(note)
