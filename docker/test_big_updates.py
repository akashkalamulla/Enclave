import json
import re
import threading
import unittest
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest import mock

import big_updates
from big_updates import News, NoAnswer, Program, look_up, our_programs, read_json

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
    rows = [dict(zip(keys, row, strict=True)) | {"isEol": is_eol} for row, is_eol in zip(releases, ended, strict=True)]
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
        self.write("api/pyproject.toml", FILES["api/pyproject.toml"].replace("fastapi==0.169.1", "fastapi>=0.169"))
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
        self.assertEqual(self.look_up(TYPESCRIPT, {"version": "7.1.2"}), News(TYPESCRIPT, "7.1.2", True, None))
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
        for answer in (None, [], {}, endoflife([]), without_ours, ended_without_a_date, {"result": {"releases": [{}]}}):
            with self.subTest(answer=answer), self.assertRaisesRegex(NoAnswer, "PostgreSQL"):
                self.look_up(POSTGRES, answer)
        for version in (None, 7, "", "next"):
            with self.subTest(version=version), self.assertRaisesRegex(NoAnswer, "typescript"):
                self.look_up(TYPESCRIPT, {"version": version})


BREAKS_OFF = '{"version": '


class SmallServer:
    """Plays the public lists on this computer, also when they are broken."""

    def __init__(self, test: unittest.TestCase) -> None:
        self.answers: dict[str, list[tuple[int, str]]] = {}  # path: what comes first, second and so on. The last one stays
        self.asked: list[str] = []
        self.wake_up = threading.Event()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                outer.asked.append(self.path)
                answers = outer.answers.get(self.path, [(404, "{}")])
                status, text = answers.pop(0) if len(answers) > 1 else answers[0]
                if status == 0:  # it hangs
                    outer.wake_up.wait()
                    return
                self.send_response(status)
                if text == BREAKS_OFF:
                    self.send_header("Content-Length", "1000")
                self.end_headers()
                self.wfile.write(text.encode())

            def log_message(self, *args: Any) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        test.addCleanup(self.server.server_close)
        test.addCleanup(self.server.shutdown)
        test.addCleanup(self.wake_up.set)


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


if __name__ == "__main__":
    unittest.main()
