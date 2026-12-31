"""Looks up new versions of other people's programs, once a week on GitHub (D33).

It uses only what Python brings along, so GitHub's machine can run it as it is.
"""

import http.client
import json
import re
import time
import tomllib
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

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
BIG_STEP = {"python": 2}  # how many numbers count. 3.14 to 3.15 is a big step, for all others only the first one
IMAGE_FILES = ("compose.yaml", "compose.override.yaml", "compose.prod.yaml", "api/Dockerfile", "web/Dockerfile")
IMAGE_LINE = re.compile(r"^\s*(?:FROM|image:)\s+(\w+):(\d[\d.]*)", re.MULTILINE)

TIME_LIMIT = 10  # seconds for one try
BREAKS = (1, 3)  # seconds between the tries


class NoAnswer(Exception):
    """A list did not answer, or its answer makes no sense."""


class _BadMoment(NoAnswer):
    """Another try may help."""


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


def look_up(program: Program, read_json: Callable[[str], Any], today: date) -> News:
    address = LISTS[program.source].format(key=program.key)
    answer = read_json(address)
    try:
        if program.source == "endoflife":
            newest, repairs_end = _from_endoflife(answer["result"]["releases"], numbers(program.version), today)
        else:
            newest, repairs_end = numbers((answer["info"] if program.source == "pypi" else answer)["version"]), None
        is_big = numbers(big_part(program, _text(newest))) > numbers(big_part(program, program.version))
    except (KeyError, TypeError, ValueError) as error:
        raise NoAnswer(f"{program.label}: the answer of {address} makes no sense ({error!r})") from error
    return News(program, _text(newest), is_big, repairs_end)


def _from_endoflife(
    releases: list[dict[str, Any]], ours: tuple[int, ...], today: date
) -> tuple[tuple[int, ...], date | None]:
    """The newest version, and the day when the repairs for our version end."""
    out_now = {numbers(row["name"]): row for row in releases if date.fromisoformat(row["releaseDate"]) <= today}
    our_row = next((row for name, row in out_now.items() if ours[: len(name)] == name), None)
    if not our_row:
        raise ValueError("our version is not in the list")
    if our_row["isEol"] and not our_row["eolFrom"]:
        raise ValueError("the repairs for our version have ended, but the list has no date")
    return max(out_now), date.fromisoformat(our_row["eolFrom"]) if our_row["eolFrom"] else None


def read_json(url: str) -> Any:
    for pause in BREAKS:
        try:
            return _read_once(url)
        except _BadMoment:
            time.sleep(pause)
    return _read_once(url)


def _read_once(url: str) -> Any:
    request = urllib.request.Request(url, headers={"User-Agent": "big-updates"})
    try:
        with urllib.request.urlopen(request, timeout=TIME_LIMIT) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as error:
        error.close()
        kind = _BadMoment if error.code == 429 or error.code >= 500 else NoAnswer
        raise kind(f"{url} answers with the error {error.code}") from error
    except (OSError, http.client.HTTPException) as error:
        raise _BadMoment(f"{url} does not answer ({error})") from error
    except ValueError as error:
        raise NoAnswer(f"{url} answers with something that is not JSON") from error
