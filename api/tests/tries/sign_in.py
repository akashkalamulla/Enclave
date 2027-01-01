"""Feature 3: signing in with a password and a code from the owner's own phone."""

import time
from collections.abc import Callable
from getpass import getpass
from typing import Any

import database
import httpx2
import segno
from browser import Browser
from fakes.phone import App
from sqlalchemy import text
from tries.looking import connected, fingerprint_of_enclave
from tries.report import Report, Step
from tries.server import running_server

EMAIL = "test@example.com"
CLOCK: Callable[[], float] = time.time
TEST_DATABASE = f"docker compose exec postgres psql -U enclave -d {database.NAME} -c"


class Hands:
    """What the owner does. The tests of this script have hands of their own, with a made-up phone."""

    def type_password(self, words: str) -> str:
        return getpass(f"   >>> {words}: ")

    def scan(self, address: str, key: str) -> None:
        print()
        segno.make(address).terminal(compact=True)
        groups = " ".join(key[start : start + 4] for start in range(0, len(key), 4))
        print(f"\n         You can't scan it? Type this key into your app: {groups}")

    def type_code(self, words: str) -> str:
        return input(f"   >>> {words}: ").replace(" ", "")


def steps() -> list[Step]:
    enclave = Enclave()
    return [enclave.remember, everything_about_signing_in, enclave.compare, look_yourself]


class Enclave:
    """The owner's own database "enclave". Nothing here may change it."""

    def __init__(self) -> None:
        self._before: dict[str, str] = {}

    async def remember(self, report: Report) -> None:
        self._before = await fingerprint_of_enclave()

    async def compare(self, report: Report) -> None:
        report.step('I look at your own database "enclave" again.')
        now = await fingerprint_of_enclave()
        report.came_out(now == self._before, "Every table is the same as before")


async def everything_about_signing_in(report: Report) -> None:
    await database.rebuild()
    with running_server(CLOCK) as address:
        owner = Owner(report, Hands(), address)
        try:
            await owner.sets_up()
            await owner.signs_in()
            await owner.is_refused()
            await owner.types_three_wrong_codes()
            await owner.finds_the_way_back()
            await owner.uses_a_recovery_code()
        except EOFError:
            report.came_out(False, "I need your keyboard. Start it in a normal terminal window, without -T")


class Owner:
    """Plays the page, and asks the real owner only for what a page would ask."""

    def __init__(self, report: Report, hands: Hands, address: str) -> None:
        self._report = report
        self._hands = hands
        self._address = address
        self._browser = self._new_browser()
        self._password = ""
        self._recovery_codes: list[str] = []
        self._last_code = ""
        self._app: App  # Comes with the setup

    async def sets_up(self) -> None:
        self._report.step("The first setup. Choose a TEST password. Never type a real one here.")
        while True:
            self._password = self._hands.type_password(
                "A test password, at least 12 signs (you don't see it)"
            )
            answer = await self._browser.post("/setup", {"email": EMAIL, "password": self._password})
            if answer.status_code != 422:
                break
            self._report.say("Enclave wants 12 to 200 signs. Once more.")
        self._came(answer, "201", "The owner is made")
        self._came(
            await self._browser.get("/sessions"),
            "403 setup_not_finished",
            "Before the first code, all else is closed",
        )

        new_app = (await self._browser.post("/security/totp")).json()
        self._app = App(new_app["key"], CLOCK)
        self._report.step("Scan this with the authenticator app on your phone.")
        self._hands.scan(new_app["address"], new_app["key"])
        while True:
            self._last_code = self._hands.type_code("The code that your app shows now")
            answer = await self._browser.post("/security/totp/confirm", {"code": self._last_code})
            if answer.status_code not in (400, 422):
                break
            self._report.say("Enclave says no to this code. Once more.")
            self._report.say("If that happens again and again: is the clock of your phone set by itself?")
        self._came(answer, "200", "The setup is finished")
        self._recovery_codes = answer.json().get("recovery_codes", [])
        self._report.came_out(
            len(self._recovery_codes) == 10, f"You get 10 recovery codes, like {self._recovery_codes[0]}"
        )
        again = await self._new_browser().post("/setup", {"email": EMAIL, "password": "a thief was here"})
        self._came(again, "409 setup_closed", "Somebody starts the setup again: it is closed for good")

    async def signs_in(self) -> None:
        self._report.step("You sign in. Wait until your app shows a NEW code: the last one is used.")
        self._browser = self._new_browser()
        answer = await self._sign_in(self._browser, self._ask_for_a_new_code())
        self._came(answer, "200 done", "Email, password and code are right, and you are in")
        self._came(await self._browser.get("/sessions"), "200", "Your list of sessions opens")

    async def is_refused(self) -> None:
        self._report.step("Now I try what must not work. The password is right each time but once.")
        used = await self._sign_in(self._new_browser(), self._last_code)
        self._came(used, "401 wrong_sign_in", "The same code once more")
        wrong = await self._sign_in(self._new_browser(), self._app.wrong_code())
        self._came(wrong, "401 wrong_sign_in", "A wrong code")
        password = await self._sign_in(
            self._new_browser(), self._app.wrong_code(), password="not yours at all"
        )
        self._came(password, "401 wrong_sign_in", "A wrong password")
        self._report.came_out(
            used.content == wrong.content == password.content,
            "The three answers are exactly the same, so a thief learns nothing",
        )
        alone = await self._new_browser().post("/auth/password", {"email": EMAIL, "password": self._password})
        self._came(alone, "422 validation_failed", "The password alone, without a code")
        self._came(await self._browser.get("/sessions"), "200", "You are still in: a mistake is no alarm")

    async def types_three_wrong_codes(self) -> None:
        self._report.step("The tripwire: 3 wrong codes in a row, with the right password.")
        second = self._new_browser()
        self._came(
            await self._recover(second, 0), "200 done", "I sign in on a second device, with a recovery code"
        )
        await self._count_is(0, "A complete sign-in begins the count again")
        for count in (1, 2, 3):
            self._came(
                await self._sign_in(self._new_browser(), self._app.wrong_code()),
                "401 wrong_sign_in",
                f"Wrong code number {count}",
            )
            await self._count_is(count, "The database counts")
        self._came(await self._browser.get("/sessions"), "401 signed_out", "Your browser is signed out")
        self._came(await second.get("/sessions"), "401 signed_out", "The second device too")
        ((must_change, sessions),) = await self._look(
            "SELECT must_change_password, (SELECT count(*) FROM session WHERE revoked_at IS NULL) FROM owner"
        )
        self._report.came_out(
            must_change and sessions == 0,
            f"The row of the owner says: must_change_password = {must_change}. Open sessions: {sessions}",
        )

    async def finds_the_way_back(self) -> None:
        self._report.step("The way back in: your old password and a NEW code from your app.")
        answer = await self._sign_in(self._browser, self._ask_for_a_new_code())
        self._came(answer, "200 new_password", "You are in, but only for one thing")
        self._came(
            await self._browser.get("/sessions"), "403 new_password_needed", "Everything else is closed"
        )
        same = await self._browser.put("/security/password", {"new_password": self._password})
        self._came(same, "400 same_password", "The same password again")
        while True:
            new = self._hands.type_password("Another test password (you don't see it)")
            answer = await self._browser.put("/security/password", {"new_password": new})
            if answer.status_code not in (400, 422):
                break
            self._report.say("It must be another one than before, with 12 to 200 signs. Once more.")
        self._came(answer, "200 done", "The new password is saved, and you are in")
        self._came(await self._browser.get("/sessions"), "200", "Your list of sessions opens again")
        self._password = new
        await self._count_is(0, "The count begins again")

    async def uses_a_recovery_code(self) -> None:
        self._report.step("You have no phone at hand: one recovery code, with the new password.")
        answer = await self._recover(self._new_browser(), 1)
        self._came(answer, "200 done", f"It signs you in. {answer.json().get('codes_left')} codes are left")
        self._came(
            await self._recover(self._new_browser(), 1),
            "401 wrong_sign_in",
            "The same recovery code once more",
        )

    def _ask_for_a_new_code(self) -> str:
        # Checked here first. Otherwise a typing mistake of the owner would count as one of the wrong codes
        while True:
            code = self._hands.type_code("The new code from your app")
            if code == self._last_code:
                self._report.say("That is the code from before. Wait for the next one, at most 30 seconds.")
            elif code not in {self._app.code(later) for later in (-30, 0, 30)}:
                self._report.say("That is not what your app shows now. Look again.")
            else:
                self._last_code = code
                return code

    def _new_browser(self) -> Browser:
        return Browser(self._address)

    async def _sign_in(self, browser: Browser, code: str, password: str | None = None) -> httpx2.Response:
        return await browser.post(
            "/auth/password", {"email": EMAIL, "password": password or self._password, "code": code}
        )

    async def _recover(self, browser: Browser, number: int) -> httpx2.Response:
        fields = {"email": EMAIL, "password": self._password, "recovery_code": self._recovery_codes[number]}
        return await browser.post("/auth/recovery-code", fields)

    def _came(self, answer: httpx2.Response, expected: str, words: str) -> None:
        """`expected` is the number of the answer, and its word if it has one: "401 wrong_sign_in"."""
        body = answer.json() if answer.content else {}
        said = str(answer.status_code)
        if isinstance(body, dict):
            said = " ".join([said, *(body[name] for name in ("code", "next") if name in body)])
        self._report.came_out(said == expected, f"{words}. [{said}]")

    async def _count_is(self, expected: int, words: str) -> None:
        ((count,),) = await self._look("SELECT wrong_codes FROM owner")
        self._report.came_out(count == expected, f"{words}: wrong codes in a row = {count}")

    async def _look(self, command: str) -> list[Any]:
        async with connected(database.address("db_app_url")) as connection:
            return list(await connection.execute(text(command)))


async def look_yourself(report: Report) -> None:
    report.step(f'Now you: look into the test database "{database.NAME}" yourself.')
    report.say(f'{TEST_DATABASE} "SELECT created_at, method, result, reason FROM login_attempt ORDER BY 1"')
    report.say("  Every try has left a trace, also the refused ones, with the real reason.")
    report.say(f'{TEST_DATABASE} "SELECT password_hash, totp_secret_enc FROM owner"')
    report.say("  Your test password and the key of your app: nobody can read them.")
    report.say(f'At the end, delete the entry "Enclave: {EMAIL}" in your app.')
