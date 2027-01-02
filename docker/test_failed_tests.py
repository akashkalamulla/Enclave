import tempfile
import unittest
from pathlib import Path
from urllib.parse import unquote
from xml.sax.saxutils import quoteattr

from failed_tests import notes, secrets_in

# Made up, in the form that dev_secrets.py makes
PASSWORD = "hPp0tJ9Yc-Lq7_Vd2sWx81RkZbNfAeGmTuCyO3iKj5E"
KEY = "q83v/EiM+4mQ0aBcDe7fGh1JkLmNoPqRsTuVwXyZ012="
ADDRESS = f"postgresql+asyncpg://enclave_app:{PASSWORD}@postgres:5432/enclave"

# What the three programs really write, only shorter
PYTEST = """<?xml version="1.0" encoding="utf-8"?><testsuites name="pytest tests"><testsuite name="pytest">
<testcase classname="tests.unit.test_ip" name="test_it_is_fine" time="0.001" />
<testcase classname="tests.unit.test_jobs" name="test_two_errors" time="0.3"><failure message="JobError: no">
&gt;           (job,) = jobs
E           ValueError: too many values to unpack (expected 1, got 2)

tests/unit/test_jobs.py:18:
src/enclave/jobs.py:20: ValueError

The above exception was the direct cause of the following exception:

&gt;           raise JobError("no") from exc
E           JobError: no

tests/unit/test_jobs.py:18:
src/enclave/jobs.py:22: JobError</failure></testcase>
<testcase classname="tests.unit.test_jobs" name="test_it_waits" time="10.1"><error message="TimeoutError">
&gt;       await until(works)

tests/unit/test_jobs.py:32:
.venv/lib/python3.14/site-packages/other/src/other.py:7: in wait
/usr/local/lib/python3.14/asyncio/timeouts.py:115: TimeoutError</error></testcase>
<testcase classname="" name="tests.unit.test_config" time="0.000"><error message="collection failure">
tests/unit/test_config.py:1: in &lt;module&gt;
    from enclave import gone
E   ImportError: cannot import name 'gone' from 'enclave' (/app/src/enclave/__init__.py)</error></testcase>
</testsuite></testsuites>"""
VITEST = """<?xml version="1.0" encoding="UTF-8" ?>
<testsuites name="vitest tests" tests="1" failures="1">
    <testsuite name="src/App.test.tsx">
        <testcase classname="src/App.test.tsx" name="the menu &gt; shows four pages" time="0.007">
            <failure message="expected 3 to be 4 // Object.is equality" type="AssertionError">
AssertionError: expected 3 to be 4 // Object.is equality
 \u276f getPages node_modules/@testing-library/dom/dist/query-helpers.js:76:38
 \u276f inMenu src/App.test.tsx:6:41
            </failure>
        </testcase>
    </testsuite>
</testsuites>"""
PLAYWRIGHT = """<testsuites id="" name=""><testsuite name="shell.spec.ts">
<testcase name="the server \u203a answers" classname="shell.spec.ts" time="0.089">
<system-out><![CDATA[[[ATTACHMENT|failed/trace.zip]]]]></system-out>
<failure message="expect(received).toBe(expected) // Object.is equality" type="expect.toBe">
<![CDATA[  shell.spec.ts:10:1 \u203a the server \u203a answers

    Error: expect(received).toBe(expected) // Object.is equality

    Expected: 418
    Received: 200

    > 12 |   expect(answer.status()).toBe(418);
        at /app/e2e/shell.spec.ts:12:27
]]></failure></testcase></testsuite></testsuites>"""


def report(*failed: tuple[str, str]) -> str:
    """A report with these failed tests: each name with its reason."""
    cases = "".join(
        f'<testcase classname="tests.a" name={quoteattr(name)}>'
        f"<failure message={quoteattr(reason)} /></testcase>"
        for name, reason in failed
    )
    return f"<testsuites><testsuite>{cases}</testsuite></testsuites>"


def shown(report: str, *secrets: str) -> list[tuple[str, str]]:
    """What somebody sees on GitHub: the name and the reason of each note."""
    found = []
    for note in notes(report.encode(), secrets):
        _, name, reason = note.split("::", 2)
        found.append((unquote(name.removeprefix("error title=")), unquote(reason)))
    return found


class NameAndReason(unittest.TestCase):
    def test_pytest(self) -> None:
        self.assertEqual(
            shown(PYTEST),
            [
                (
                    "tests.unit.test_jobs test_two_errors",
                    "ValueError: too many values to unpack (expected 1, got 2)\nJobError: no\n"
                    "at tests/unit/test_jobs.py:18, src/enclave/jobs.py:20, src/enclave/jobs.py:22",
                ),
                ("tests.unit.test_jobs test_it_waits", "TimeoutError\nat tests/unit/test_jobs.py:32"),
                (
                    "tests.unit.test_config",
                    "ImportError: cannot import name 'gone' from 'enclave' (/app/src/enclave/__init__.py)\n"
                    "at tests/unit/test_config.py:1",
                ),
            ],
        )

    def test_vitest(self) -> None:
        self.assertEqual(
            shown(VITEST),
            [
                (
                    "src/App.test.tsx the menu > shows four pages",
                    "expected 3 to be 4 // Object.is equality\nat src/App.test.tsx:6",
                )
            ],
        )

    def test_playwright(self) -> None:
        self.assertEqual(
            shown(PLAYWRIGHT),
            [
                (
                    "shell.spec.ts the server \u203a answers",
                    "expect(received).toBe(expected) // Object.is equality\nExpected: 418\nReceived: 200\n"
                    "at e2e/shell.spec.ts:12",
                )
            ],
        )

    def test_nothing_failed_or_there_is_no_report(self) -> None:
        for nothing in (report(), "", "\n"):
            with self.subTest(nothing):
                self.assertEqual(shown(nothing), [])


class OnGitHub(unittest.TestCase):
    def test_signs_that_mean_something_there(self) -> None:
        self.assertEqual(
            notes(report(("test_x[a,b: 50 %]", "100 % wrong\r\n::error title=x::made up")).encode(), []),
            ["::error title=tests.a test_x[a%2Cb%3A 50 %25]::100 %25 wrong%0D%0A::error title=x::made up"],
        )

    def test_a_long_text_is_cut(self) -> None:
        self.assertEqual(
            shown(report(("n" * 500, "r" * 5000))),
            [("tests.a " + "n" * 192 + "...", "r" * 1000 + "...")],
        )

    def test_it_shows_only_ten_so_the_last_one_names_all_others(self) -> None:
        failed = [(f"test_{number}", "no") for number in range(12)]
        first_ten = [(f"tests.a {name}", reason) for name, reason in failed[:10]]
        self.assertEqual(shown(report(*failed[:10])), first_ten)
        self.assertEqual(
            shown(report(*failed)),
            [*first_ten[:9], ("3 more tests failed", "tests.a test_9\ntests.a test_10\ntests.a test_11")],
        )


class NoSecrets(unittest.TestCase):
    def reason(self, text: str, *secrets: str) -> str:
        ((_, reason),) = shown(report(("test_x", text)), *secrets)
        return reason

    def test_a_secret_is_hidden_and_the_rest_stays(self) -> None:
        self.assertEqual(
            self.reason(f"assert '{ADDRESS}' == 'nothing'", PASSWORD, KEY),
            "assert 'postgresql+asyncpg://enclave_app:***@postgres:5432/enclave' == 'nothing'",
        )
        self.assertEqual(self.reason(f"wrong key {KEY}.", PASSWORD, KEY), "wrong key ***.")

    def test_a_part_of_it_too_because_pytest_cuts_a_long_text_in_the_middle(self) -> None:
        for part in (PASSWORD[:8], PASSWORD[-13:], PASSWORD[5:20], KEY[:11]):
            with self.subTest(part):
                self.assertEqual(self.reason(f"'{part}...'", PASSWORD, KEY), "'***...'")

    def test_our_own_cut_leaves_no_part_of_it(self) -> None:
        for known in ([PASSWORD], []):
            with self.subTest(known=bool(known)):
                self.assertEqual(self.reason(f"{'x' * 995} {PASSWORD} and more", *known), f"{'x' * 995} *** ...")

    def test_also_in_the_name_and_behind_the_e_of_pytest(self) -> None:
        self.assertEqual(shown(report((f"test_x[{KEY}]", "no")), KEY), [("tests.a test_x[***]", "no")])
        behind_the_e = PYTEST.replace("JobError: no\n", f"JobError: {PASSWORD}\n")
        self.assertIn("\nJobError: ***\n", shown(behind_the_e, PASSWORD)[0][1])

    def test_what_looks_secret_is_hidden_although_it_is_in_no_file(self) -> None:
        for kind, text in {
            "session": "4cX0uT1n7_pQ-zR9sLk2mVb8dYwEa3HfJgN6oUiC5tA",
            "key of an app": "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP",
            "key with a slash": "nq0XvQ8yG6Jm2bRt5cUeW/ZhKp9sLd3aYx7uIo1EwT4=",
            "hash": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
            "recovery code": "7KQ2-M9XD",
            "email address": "anna.b+test@example.com",
        }.items():
            with self.subTest(kind):
                self.assertEqual(self.reason(f"assert '{text}' == ''"), "assert '***' == ''")

    def test_binary_is_hidden_because_it_can_be_a_key(self) -> None:
        for text in (r"b'\x9f\x86\xd0\'}e\x9a/\xea'", r'''b"a'\x9f\x86\xd0/"'''):
            with self.subTest(text):
                self.assertEqual(self.reason(f"assert {text} == b''"), "assert *** == b''")

    def test_names_and_places_stay_because_our_code_is_public(self) -> None:
        file = "src/setup/Step2ForTheNewCodes.test.tsx"
        renamed = VITEST.replace("src/App.test.tsx", file).replace("four pages", "anna@example.com")
        ((name, reason),) = shown(renamed)
        self.assertEqual(name, f"{file} the menu > shows anna@example.com")
        self.assertEqual(reason.splitlines()[-1], f"at {file}:6")

    def test_what_helps_to_find_the_mistake_stays(self) -> None:
        for text in (
            "assert (423, 'locked', 0) == (401, 'wrong_sign_in', 4)",
            "assert '/api/v1/devices/0199c5a4-0000-7000-8000-000000000001/approve' in []",
            "assert datetime.datetime(2027, 1, 2, 10, 24, 40) == '2027-01-02T10:24:40.409Z'",
            "ConnectionRefusedError: [Errno 111] Connect call failed ('127.0.0.1', 5432)",
            "no 'test_a_good_look_at_200_addresses_that_overtakes_hides_no_failure'",
            "assert <enclave.auth.limits.AddressesWithoutAPlaceInTheLog object at 0x7f28bee44050>",
            "assert b'' == b'{\"code\": \"locked\"}'",
        ):
            with self.subTest(text):
                self.assertEqual(self.reason(text), text)


class SecretsInTheFolder(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        (self.folder / "README.md").write_text("Git ignores every file in this folder except this one.")

    def test_of_an_address_only_the_password(self) -> None:
        (self.folder / "db_app_url").write_text(ADDRESS)
        (self.folder / "server_master_key").write_text(f"{KEY}\n")
        (self.folder / "smtp_url").write_text("smtp://mailpit:1025")
        self.assertCountEqual(secrets_in(self.folder), [PASSWORD, KEY])

    def test_a_text_with_an_address_somewhere_in_it_is_secret_as_a_whole(self) -> None:
        text = '{"client_secret": "x1y2z3", "token_uri": "https://example.com/token"}'
        (self.folder / "client").write_text(text)
        self.assertEqual(secrets_in(self.folder), [text])

    def test_without_any_it_stops_because_it_could_hide_nothing(self) -> None:
        with self.assertRaises(SystemExit):
            secrets_in(self.folder)


if __name__ == "__main__":
    unittest.main()
