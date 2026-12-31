import json
import re
import threading
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest import mock
from urllib.parse import parse_qs, urlsplit

import big_updates
from big_updates import GitHub, News, NoAnswer, Program, look_up, main, our_programs, read_json, write_down

TODAY = date(2026, 12, 31)
FINGERPRINT = "@sha256:" + "a" * 64
FILES = {
    "compose.yaml": f"""
services:
  postgres:
    image: postgres:18.7-trixie{FINGERPRINT}
  redis:
    # image: redis:7.0.0 was before
    image: redis:8.8.6-trixie{FINGERPRINT}
""",
    "compose.override.yaml": f"""
services:
  mailpit:
    image: axllent/mailpit:v1.35.1{FINGERPRINT}
  tools:
    image: python:3.14.11-slim-trixie{FINGERPRINT}
""",
    "compose.prod.yaml": "services: {}\n",
    "api/Dockerfile": f"""
FROM python:3.14.11-slim-trixie{FINGERPRINT} AS base
FROM base AS uv
COPY --from=ghcr.io/astral-sh/uv:0.14.0{FINGERPRINT} /uv /usr/local/bin/uv
""",
    "web/Dockerfile": f"""
FROM node:26.15.1-trixie-slim{FINGERPRINT} AS base
FROM mcr.microsoft.com/playwright:v1.66.1-noble{FINGERPRINT} AS e2e
""",
    "api/pyproject.toml": """
[project]
dependencies = ["fastapi==0.169.1", "uvicorn[standard]==0.58.0"]
[dependency-groups]
dev = ["pytest-asyncio==1.5.0"]
""",
    "web/package.json": """
{"dependencies": {"react": "19.3.1"}, "devDependencies": {"@types/node": "26.6.12", "typescript": "6.0.3"}}
""",
}
LISTS: dict[str, Any] = {
    "endoflife/python": [("3.15", "2026-10-09", "2031-10-31"), ("3.14", "2025-10-07", "2030-10-31")],
    "endoflife/postgresql": [("19", "2026-11-19", "2031-11-19"), ("18", "2025-09-25", "2030-11-14")],
    # 8.12 is newer than 8.8, although "8.8" comes later in the alphabet
    "endoflife/redis": [("8.12", "2026-11-22", None), ("8.8", "2026-05-25", "2027-01-29")],
    "endoflife/nodejs": [("26", "2026-05-05", "2029-04-30")],
}
REDIS = Program("endoflife", "redis", "Redis", "8.8.6", "the short notes")
POSTGRES = Program("endoflife", "postgresql", "PostgreSQL", "18.7", "the database")
PYTHON = Program("endoflife", "python", "Python", "3.14.11", "the server")
TYPESCRIPT = Program("npm", "typescript", "typescript", "6.0.3", "the tools of the page")


def endoflife(releases: list[tuple[str, str, str | None]]) -> dict[str, Any]:
    keys = ("name", "releaseDate", "eolFrom")
    ended = [end is not None and date.fromisoformat(end) <= TODAY for _, _, end in releases]
    rows = [
        dict(zip(keys, row, strict=True)) | {"isEol": is_eol}
        for row, is_eol in zip(releases, ended, strict=True)
    ]
    return {"result": {"releases": rows}}


class OurPrograms(unittest.TestCase):
    def setUp(self) -> None:
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name)
        for name, text in FILES.items():
            self.write(name, text)

    def write(self, name: str, text: str) -> None:
        (self.repo / name).parent.mkdir(exist_ok=True)
        (self.repo / name).write_text(text)

    def test_the_four_images_and_every_direct_package(self) -> None:
        found = [(p.source, p.key, p.version) for p in our_programs(self.repo)]
        self.assertEqual(
            found,
            [
                ("endoflife", "python", "3.14.11"),
                ("endoflife", "postgresql", "18.7"),
                ("endoflife", "redis", "8.8.6"),
                ("endoflife", "nodejs", "26.15.1"),
                ("pypi", "fastapi", "0.169.1"),
                ("pypi", "uvicorn", "0.58.0"),
                ("pypi", "pytest-asyncio", "1.5.0"),
                ("npm", "react", "19.3.1"),
                ("npm", "@types/node", "26.6.12"),
                ("npm", "typescript", "6.0.3"),
            ],
        )

    def test_which_part_of_enclave_uses_it(self) -> None:
        used_by = {p.key: p.used_by for p in our_programs(self.repo)}
        self.assertEqual(used_by["postgresql"], "the database")
        self.assertEqual(used_by["fastapi"], "the server")
        self.assertEqual(used_by["pytest-asyncio"], "the tools that test the server")
        self.assertEqual(used_by["react"], "the page")
        self.assertEqual(used_by["typescript"], "the tools that build and test the page")

    def test_the_older_one_counts_when_two_files_differ(self) -> None:
        self.write("api/Dockerfile", FILES["api/Dockerfile"].replace("3.14.11", "3.9.2"))
        self.assertEqual(our_programs(self.repo)[0].version, "3.9.2")

    def test_a_missing_image_is_an_error_with_its_name(self) -> None:
        self.write("web/Dockerfile", "FROM scratch\n")
        with self.assertRaisesRegex(ValueError, "node"):
            our_programs(self.repo)

    def test_a_package_without_an_exact_version_is_an_error_with_its_name(self) -> None:
        self.write(
            "api/pyproject.toml", FILES["api/pyproject.toml"].replace("fastapi==0.169.1", "fastapi>=0.169")
        )
        with self.assertRaisesRegex(ValueError, "fastapi"):
            our_programs(self.repo)


class LookUp(unittest.TestCase):
    def look_up(self, program: Program, answer: Any) -> News:
        return look_up(program, lambda url: answer, TODAY)

    def from_list(self, program: Program) -> News:
        return self.look_up(program, endoflife(LISTS[f"endoflife/{program.key}"]))

    def test_the_address_of_each_list(self) -> None:
        asked = []

        def answer(url: str) -> Any:
            asked.append(url)
            return {"info": {"version": "1.0"}, "version": "1.0"} | endoflife([("18", "2025-09-25", None)])

        fastapi = Program("pypi", "fastapi", "fastapi", "0.169.1", "the server")
        types = Program("npm", "@types/node", "@types/node", "26.6.12", "the page")
        for program in (POSTGRES, fastapi, types):
            look_up(program, answer, TODAY)
        self.assertEqual(
            asked,
            [
                "https://endoflife.date/api/v1/products/postgresql/",
                "https://pypi.org/pypi/fastapi/json",
                "https://registry.npmjs.org/@types/node/latest",
            ],
        )

    def test_a_new_first_number_is_big(self) -> None:
        self.assertEqual(self.from_list(POSTGRES), News(POSTGRES, "19", True, date(2030, 11, 14)))

    def test_for_python_the_second_number_is_big_too(self) -> None:
        self.assertEqual(self.from_list(PYTHON), News(PYTHON, "3.15", True, date(2030, 10, 31)))

    def test_a_new_third_number_of_python_is_small(self) -> None:
        self.assertFalse(self.look_up(PYTHON, endoflife([("3.14", "2025-10-07", "2030-10-31")])).is_big)

    def test_a_new_second_number_is_small_for_the_others(self) -> None:
        self.assertEqual(self.from_list(REDIS), News(REDIS, "8.12", False, date(2027, 1, 29)))

    def test_a_version_that_comes_in_the_future_does_not_count(self) -> None:
        tomorrow = str(TODAY + timedelta(days=1))
        releases = [("20", tomorrow, None), *LISTS["endoflife/postgresql"]]
        self.assertEqual(self.look_up(POSTGRES, endoflife(releases)).newest, "19")

    def test_a_package_has_no_end_of_repairs(self) -> None:
        self.assertEqual(
            self.look_up(TYPESCRIPT, {"version": "7.1.2"}), News(TYPESCRIPT, "7.1.2", True, None)
        )
        self.assertFalse(self.look_up(TYPESCRIPT, {"version": "6.1.0"}).is_big)

    def test_before_one_only_the_step_to_one_is_big(self) -> None:
        fastapi = Program("pypi", "fastapi", "fastapi", "0.169.1", "the server")
        self.assertFalse(self.look_up(fastapi, {"info": {"version": "0.170.8"}}).is_big)
        self.assertTrue(self.look_up(fastapi, {"info": {"version": "1.0.0"}}).is_big)

    def test_only_numbers_of_a_foreign_version_come_through(self) -> None:
        self.assertEqual(self.look_up(TYPESCRIPT, {"version": "7.1.2-rc1 @somebody"}).newest, "7.1.2")

    def test_nonsense_is_no_answer(self) -> None:
        without_ours = endoflife([("19", "2026-11-19", None)])
        ended_without_a_date = endoflife([("18", "2025-09-25", None)])
        ended_without_a_date["result"]["releases"][0]["isEol"] = True
        broken_row: Any = {"result": {"releases": [{}]}}
        answers: list[Any] = [None, [], {}, endoflife([]), without_ours, ended_without_a_date, broken_row]
        for answer in answers:
            with self.subTest(answer=answer), self.assertRaisesRegex(NoAnswer, "PostgreSQL"):
                self.look_up(POSTGRES, answer)
        for version in (None, 7, "", "next"):
            with self.subTest(version=version), self.assertRaisesRegex(NoAnswer, "typescript"):
                self.look_up(TYPESCRIPT, {"version": version})


BREAKS_OFF = '{"version": '


class SmallServer:
    """Plays the public lists on this computer, also when they are broken."""

    def __init__(self, test: unittest.TestCase) -> None:
        self.answers: dict[
            str, list[tuple[int, str]]
        ] = {}  # path: what comes first, second and so on. The last one stays
        self.asked: list[str] = []
        self.wake_up = threading.Event()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                outer.asked.append(self.path)
                content = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or "null")
                status, text = outer.answer(
                    self.command, self.path, content, self.headers.get("Authorization")
                )
                if status == 0:  # it hangs
                    outer.wake_up.wait()
                    return
                self.send_response(status)
                if text == BREAKS_OFF:
                    self.send_header("Content-Length", "1000")
                self.end_headers()
                self.wfile.write(text.encode())

            do_POST = do_PATCH = do_GET

            def log_message(self, *args: Any) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()
        test.addCleanup(self.server.server_close)
        test.addCleanup(self.server.shutdown)
        test.addCleanup(self.wake_up.set)

    def answer(self, method: str, path: str, content: Any, password: str | None) -> tuple[int, str]:
        answers = self.answers.get(path, [(404, "{}")])
        return answers.pop(0) if len(answers) > 1 else answers[0]


class SmallGitHub(SmallServer):
    """Plays the issues of one repository, with the rules of GitHub that count here."""

    ROBOT = "github-actions[bot]"

    def __init__(self, test: unittest.TestCase) -> None:
        super().__init__(test)
        self.issues: list[dict[str, Any]] = []
        self.comments: dict[int, list[dict[str, Any]]] = {}
        self.labels: list[str] = []
        self.written: list[str] = []
        self.broken: set[str] = set()  # for example "POST comments"

    def add_issue(self, content: dict[str, Any], login: str = ROBOT) -> dict[str, Any]:
        number = len(self.issues) + 1
        issue = {"number": number, "state": "open", "user": {"login": login}} | content
        self.issues.append(issue)
        self.comments[number] = []
        return issue

    def add_comment(self, number: int, body: str, login: str = ROBOT) -> None:
        self.comments[number].append({"user": {"login": login}, "body": body})

    def texts(self, number: int = 1) -> list[str]:
        return [comment["body"] for comment in self.comments[number]]

    def answer(self, method: str, path: str, content: Any, password: str | None) -> tuple[int, str]:
        if not path.startswith("/repos/somebody/vault/"):
            return super().answer(method, path, content, password)
        if password != "Bearer the-token":
            return 401, "{}"
        parts = urlsplit(path).path.split("/")[4:]  # "issues", "1", "comments"
        if f"{method} {parts[-1]}" in self.broken:
            return 500, "{}"
        if method != "GET":
            self.written.append(f"{method} {'/'.join(parts)}")
        match method, parts:
            case "GET", ["issues"]:
                return self.page(path, [issue for issue in self.issues if issue["state"] == "open"])
            case "GET", ["issues", number, "comments"]:
                return self.page(path, self.comments[int(number)])
            case "POST", ["labels"]:
                if content["name"] in self.labels:
                    return 422, "{}"
                self.labels.append(content["name"])
            case "POST", ["issues"]:
                return 201, json.dumps(self.add_issue(content))
            case "POST", ["issues", number, "comments"]:
                self.add_comment(int(number), content["body"])
            case "PATCH", ["issues", number]:
                self.issues[int(number) - 1].update(content)
            case _:
                return 404, "{}"
        return 200, "{}"

    def page(self, path: str, rows: list[Any]) -> tuple[int, str]:
        query = parse_qs(urlsplit(path).query)
        size, number = int(query["per_page"][0]), int(query["page"][0])
        return 200, json.dumps(rows[size * (number - 1) : size * number])


class ReadJson(unittest.TestCase):
    def setUp(self) -> None:
        self.server = SmallServer(self)
        for change in (mock.patch.object(big_updates, "TIME_LIMIT", 0.2), mock.patch("time.sleep")):
            change.start()
            self.addCleanup(change.stop)

    def test_an_answer(self) -> None:
        self.server.answers["/x"] = [(200, '{"version": "7.1.2"}')]
        self.assertEqual(read_json(self.server.url + "/x"), {"version": "7.1.2"})

    def test_it_tries_again_when_the_list_has_a_bad_moment(self) -> None:
        for bad_moment in ((503, ""), (0, ""), (200, BREAKS_OFF)):
            with self.subTest(bad_moment=bad_moment):
                self.server.answers["/x"] = [bad_moment, bad_moment, (200, "[1]")]
                self.assertEqual(read_json(self.server.url + "/x"), [1])

    def test_it_gives_up_after_three_tries(self) -> None:
        for status in (500, 429, 0):
            with self.subTest(status=status):
                self.server.asked.clear()
                self.server.answers["/x"] = [(status, "")]
                with self.assertRaisesRegex(NoAnswer, re.escape(self.server.url + "/x")):
                    read_json(self.server.url + "/x")
                self.assertEqual(len(self.server.asked), 3)

    def test_a_clear_no_is_not_asked_again(self) -> None:
        with self.assertRaises(NoAnswer):
            read_json(self.server.url + "/missing")
        self.assertEqual(self.server.asked, ["/missing"])

    def test_a_page_that_is_not_json(self) -> None:
        self.server.answers["/x"] = [(200, "<html>Please wait</html>")]
        with self.assertRaises(NoAnswer):
            read_json(self.server.url + "/x")

    def test_nobody_there(self) -> None:
        with self.assertRaises(NoAnswer):
            read_json("http://127.0.0.1:1/x")


class WriteDown(unittest.TestCase):
    def setUp(self) -> None:
        self.server = SmallGitHub(self)
        self.github = GitHub(self.server.url + "/repos/somebody/vault", "the-token")
        pause = mock.patch("time.sleep")
        pause.start()
        self.addCleanup(pause.stop)

    def write_down(self, news: News, today: date = TODAY) -> None:
        write_down(news, self.github, "somebody", today)

    def test_a_big_version_opens_an_issue_that_says_everything(self) -> None:
        self.write_down(News(POSTGRES, "19", True, date(2030, 11, 14)))
        [issue] = self.server.issues
        self.assertEqual(issue["title"], "PostgreSQL 18 → 19")
        self.assertEqual((issue["labels"], issue["assignees"]), (["big-update"], ["somebody"]))
        for text in ("PostgreSQL 18.7", "PostgreSQL 19", "the database", "until 2030-11-14"):
            self.assertIn(text, issue["body"])
        self.assertEqual(self.server.labels, ["big-update"])
        self.assertEqual(self.server.texts(), [])

    def test_the_title_shows_the_numbers_that_count(self) -> None:
        self.write_down(News(PYTHON, "3.15", True, None))
        self.write_down(News(TYPESCRIPT, "7.1.2", True, None))
        self.assertEqual([i["title"] for i in self.server.issues], ["Python 3.14 → 3.15", "typescript 6 → 7"])

    def test_no_date_is_said_and_not_hidden(self) -> None:
        self.write_down(News(TYPESCRIPT, "7.1.2", True, None))
        self.assertIn("no date", self.server.issues[0]["body"])

    def test_nothing_new_writes_nothing(self) -> None:
        self.write_down(News(REDIS, "8.12", False, None))
        self.write_down(News(REDIS, "8.12", False, TODAY + timedelta(days=91)))
        self.assertEqual(self.server.written, [])

    def test_a_second_run_writes_nothing(self) -> None:
        for news in (
            News(POSTGRES, "19", True, date(2030, 11, 14)),
            News(REDIS, "8.12", False, date(2027, 1, 29)),
        ):
            self.write_down(news)
            self.server.written.clear()
            self.write_down(news)
            self.assertEqual(self.server.written, [])

    def test_a_newer_big_version_changes_the_open_issue_and_says_so(self) -> None:
        self.write_down(News(POSTGRES, "19", True, date(2030, 11, 14)))
        self.write_down(News(POSTGRES, "20", True, date(2030, 11, 14)))
        [issue] = self.server.issues
        self.assertEqual(issue["title"], "PostgreSQL 18 → 20")
        self.assertIn("PostgreSQL 20", issue["body"])
        self.assertEqual(len(self.server.texts()), 1)
        self.assertIn("PostgreSQL 18 → 20", self.server.texts()[0])

    def test_a_small_step_of_the_new_version_sends_no_email(self) -> None:
        self.write_down(News(TYPESCRIPT, "7.1.2", True, None))
        self.write_down(News(TYPESCRIPT, "7.2.0", True, None))
        self.assertEqual(self.server.texts(), [])

    def test_one_reminder_for_each_step(self) -> None:
        end = date(2030, 11, 14)
        counts = []
        for days in (91, 90, 83, 31, 30, 1, 0, -7):
            self.write_down(News(POSTGRES, "19", True, end), today=end - timedelta(days=days))
            counts.append(len(self.server.texts()))
        self.assertEqual(counts, [0, 1, 1, 1, 2, 2, 3, 3])
        self.assertIn("2030-11-14", self.server.texts()[0])
        self.assertIn("have ended", self.server.texts()[2])

    def test_a_late_first_run_sends_only_the_nearest_reminder(self) -> None:
        self.write_down(News(REDIS, "8.12", False, date(2027, 1, 29)))
        self.assertEqual(len(self.server.texts()), 1)
        for text in ("Redis 8.8.6", "2027-01-29", "Days left: 29"):
            self.assertIn(text, self.server.texts()[0])

    def test_a_new_end_date_starts_the_reminders_again(self) -> None:
        self.write_down(News(POSTGRES, "19", True, TODAY + timedelta(days=80)))
        self.write_down(News(POSTGRES, "19", True, TODAY + timedelta(days=60)))
        self.assertEqual(len(self.server.texts()), 2)

    def test_the_end_of_repairs_counts_too_when_a_small_update_is_enough(self) -> None:
        self.write_down(News(REDIS, "8.12", False, TODAY + timedelta(days=90)))
        [issue] = self.server.issues
        self.assertEqual(issue["title"], "Redis: repairs only until 2027-03-31")
        for text in ("small update is enough", "Redis 8.8.6", "Redis 8.12"):
            self.assertIn(text, issue["body"])

    def test_the_issue_waits_while_the_update_is_only_in_dev(self) -> None:
        self.write_down(News(POSTGRES, "19", True, date(2030, 11, 14)))
        self.server.written.clear()
        updated = Program("endoflife", "postgresql", "PostgreSQL", "19.0", "the database")
        self.write_down(News(updated, "19", False, date(2031, 11, 19)))
        self.assertEqual(self.server.written, [])
        self.assertEqual(self.server.issues[0]["state"], "open")

    def test_an_issue_that_was_closed_too_early_comes_again(self) -> None:
        self.write_down(News(POSTGRES, "19", True, None))
        self.server.issues[0]["state"] = "closed"
        self.write_down(News(POSTGRES, "19", True, None))
        self.assertEqual([issue["state"] for issue in self.server.issues], ["closed", "open"])

    def test_what_a_stranger_writes_does_not_count(self) -> None:
        news = News(REDIS, "8.12", False, date(2027, 1, 29))
        self.write_down(news)
        issue, [reminder] = self.server.issues[0], self.server.texts()
        copy = {"title": issue["title"], "body": issue["body"]}
        self.server.issues.clear()
        self.server.add_issue(copy, login="stranger")
        self.write_down(news)
        self.assertEqual(len(self.server.issues), 2)
        self.server.comments[2].clear()
        self.server.add_comment(2, reminder, login="stranger")
        self.write_down(news)
        self.assertEqual(len(self.server.comments[2]), 2)

    def test_it_reads_every_page(self) -> None:
        news = News(REDIS, "8.12", False, date(2027, 1, 29))
        for _ in range(250):
            self.server.add_issue({"title": "Hello", "body": None}, login="stranger")
        self.write_down(news)
        self.server.comments[251][:0] = [{"user": {"login": "stranger"}, "body": "Hi"}] * 250
        self.server.written.clear()
        self.write_down(news)
        self.assertEqual(self.server.written, [])

    def test_a_reminder_that_did_not_get_through_comes_with_the_next_run(self) -> None:
        news = News(REDIS, "8.12", False, date(2027, 1, 29))
        self.server.broken = {"POST comments"}
        with self.assertRaises(NoAnswer):
            self.write_down(news)
        self.server.broken.clear()
        self.write_down(news)
        self.assertEqual((len(self.server.issues), len(self.server.texts())), (1, 1))

    def test_writing_is_never_tried_twice(self) -> None:
        self.server.broken = {"POST issues"}
        with self.assertRaises(NoAnswer):
            self.write_down(News(POSTGRES, "19", True, None))
        self.assertEqual(self.server.asked.count("/repos/somebody/vault/issues"), 1)


class Main(unittest.TestCase):
    def setUp(self) -> None:
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name)
        for name, text in FILES.items():
            (self.repo / name).parent.mkdir(exist_ok=True)
            (self.repo / name).write_text(text)

        self.server = SmallGitHub(self)
        for path, releases in LISTS.items():
            self.server.answers["/" + path] = [(200, json.dumps(endoflife(releases)))]
        for key in ("fastapi", "uvicorn", "pytest-asyncio"):
            self.server.answers[f"/pypi/{key}"] = [(200, '{"info": {"version": "0.1"}}')]
        for key in ("react", "@types/node", "typescript"):
            self.server.answers[f"/npm/{key}"] = [(200, '{"version": "7.1.2"}')]

        lists = {source: f"{self.server.url}/{source}/{{key}}" for source in big_updates.LISTS}
        settings = {
            "GITHUB_API_URL": self.server.url,
            "GITHUB_REPOSITORY": "somebody/vault",
            "GITHUB_REPOSITORY_OWNER": "somebody",
            "GITHUB_TOKEN": "the-token",
        }
        self.output = StringIO()
        for change in (
            mock.patch.dict(big_updates.LISTS, lists),
            mock.patch.dict("os.environ", settings),
            mock.patch("time.sleep"),
            redirect_stdout(self.output),
        ):
            change.__enter__()
            self.addCleanup(change.__exit__, None, None, None)

    def titles(self) -> list[str]:
        return [issue["title"] for issue in self.server.issues]

    def test_all_news_come_into_the_log(self) -> None:
        self.assertEqual(main([], self.repo, TODAY), 0)
        self.assertEqual(
            self.titles(),
            [
                "Python 3.14 → 3.15",
                "PostgreSQL 18 → 19",
                "Redis: repairs only until 2027-01-29",
                "typescript 6 → 7",
            ],
        )
        self.assertIn("10 programs", self.output.getvalue())
        self.assertNotIn("the-token", self.output.getvalue())

    def test_one_broken_list_is_red_and_does_not_hide_the_others(self) -> None:
        self.server.answers["/endoflife/python"] = [(500, "")]
        self.assertEqual(main([], self.repo, TODAY), 1)
        self.assertIn("PostgreSQL 18 → 19", self.titles())
        self.assertIn("/endoflife/python", self.output.getvalue())

    def test_a_github_that_does_not_answer_is_red(self) -> None:
        self.server.broken = {"GET issues"}
        self.assertEqual(main([], self.repo, TODAY), 1)

    def test_without_its_settings_it_stops(self) -> None:
        with mock.patch.dict("os.environ", clear=True), self.assertRaisesRegex(KeyError, "GITHUB"):
            main([], self.repo, TODAY)

    def test_show_prints_and_needs_no_github(self) -> None:
        with mock.patch.dict("os.environ", clear=True):
            self.assertEqual(main(["--show"], self.repo, TODAY), 0)
        self.assertEqual(self.server.written, [])
        self.assertRegex(self.output.getvalue(), r"Redis 8\.8\.6: newest 8\.12, repairs until 2027-01-29")
        self.assertRegex(
            self.output.getvalue(), r"PostgreSQL 18\.7: newest 19 \(big\), repairs until 2030-11-14"
        )


if __name__ == "__main__":
    unittest.main()
