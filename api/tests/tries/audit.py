"""Feature 4: the audit log. A made-up owner leaves some entries, and then somebody tries to change them."""

from typing import Any

import database
import httpx2
from browser import Browser
from fakes.phone import App, Clock
from sqlalchemy import text
from tries.looking import NOT_ALLOWED, TEST_DATABASE, Enclave, connected, try_and_undo
from tries.report import Report, Step
from tries.server import running_server

from enclave.db import make_engine

EMAIL, PASSWORD = "test@example.com", "only a test password"
# What the made-up owner does, and so what the log must show
STORY = [
    "setup_started",
    "authenticator_added",
    "signed_in",
    "sign_in_refused",
    "sign_in_refused",
    "recovery_code_used",
    "signed_out",
]
# The sign-in with the wrong password. Somebody who wants to hide it would change this one
TO_HIDE = 4


class Hands:
    """What the owner does in the last step. The tests of this script have hands of their own."""

    def press_enter(self, words: str) -> None:
        input(f"   >>> {words} ")


def steps() -> list[Step]:
    enclave = Enclave()
    return [enclave.remember, everything_about_the_log, enclave.compare]


async def everything_about_the_log(report: Report) -> None:
    await database.rebuild()
    clock = Clock()
    with running_server(clock) as address:
        story = Story(report, address, clock)
        await story.leaves_entries()
        await story.nobody_can_change_them()
        await story.a_changed_entry_is_found()
        await story.a_missing_end_is_found()
        await story.now_the_owner(Hands())


class Story:
    """Plays the made-up owner first, and then somebody who has the strong key of the database."""

    def __init__(self, report: Report, address: str, clock: Clock) -> None:
        self._report = report
        self._address = address
        self._clock = clock
        self._browser = Browser(address)

    async def leaves_entries(self) -> None:
        self._report.step(
            "A made-up owner does the setup, signs in, makes two mistakes, and uses a recovery code."
        )
        await self._browser.post("/setup", {"email": EMAIL, "password": PASSWORD})
        app = App((await self._browser.post("/security/totp")).json()["key"], self._clock)
        confirmed = await self._browser.post("/security/totp/confirm", {"code": app.code()})
        self._clock.forward(30)
        await self._sign_in(self._browser, code=app.code())
        await self._sign_in(Browser(self._address), code=app.code(), password="not the right one")
        await self._sign_in(Browser(self._address), code=app.wrong_code())
        second = Browser(self._address)
        await self._sign_in(second, recovery_code=confirmed.json()["recovery_codes"][0])
        await second.post("/auth/logout")

        entries = (await self._browser.get("/audit")).json()["entries"][::-1]
        self._report.say("No  time (UTC)  event                result   hash      why")
        for one in entries:
            time, short_hash, why = one["at"][11:19], one["hash"][:8], one["details"].get("reason", "")
            self._report.say(
                f"{one['seq']:>2}  {time}    {one['kind']:<19}  {one['result']:<7}  {short_hash}  {why}"
            )
        self._report.came_out(
            [one["kind"] for one in entries] == STORY, "Each of them has left exactly one entry"
        )
        await self._check_says(None)

    async def nobody_can_change_them(self) -> None:
        self._report.step("Somebody tries to change the log. Each try must be refused.")
        for who, secret in (("the server", "db_app_url"), ("the strong key", "db_migrate_url")):
            async with connected(database.address(secret)) as connection:
                for command in (
                    f"UPDATE audit_event SET result = 'allowed' WHERE seq = {TO_HIDE}",
                    f"DELETE FROM audit_event WHERE seq = {TO_HIDE}",
                    "TRUNCATE audit_event",
                ):
                    number, words = await try_and_undo(connection, text(command))
                    self._report.came_out(number == NOT_ALLOWED, f"As {who}, {command}: {words}")

    async def a_changed_entry_is_found(self) -> None:
        self._report.step(
            "The strong key can switch the guard off. I do that, and make the wrong password look fine."
        )
        await self._with_the_strong_key("ALTER TABLE audit_event DISABLE TRIGGER USER")
        await self._with_the_strong_key(f"UPDATE audit_event SET result = 'allowed' WHERE seq = {TO_HIDE}")
        await self._check_says(TO_HIDE)
        self._report.say("I put the old word back.")
        await self._with_the_strong_key(f"UPDATE audit_event SET result = 'failed' WHERE seq = {TO_HIDE}")
        await self._check_says(None)

    async def a_missing_end_is_found(self) -> None:
        self._report.step(f"I remove the newest entry, number {len(STORY)}. The others still fit together.")
        await self._with_the_strong_key(
            f"CREATE TABLE put_aside AS SELECT * FROM audit_event WHERE seq = {len(STORY)}",
            f"DELETE FROM audit_event WHERE seq = {len(STORY)}",
        )
        await self._check_says(len(STORY))
        self._report.say("I put it back.")
        await self._with_the_strong_key(
            "INSERT INTO audit_event SELECT * FROM put_aside",
            "DROP TABLE put_aside",
            "ALTER TABLE audit_event ENABLE TRIGGER USER",
        )
        await self._check_says(None)

    async def now_the_owner(self, hands: Hands) -> None:
        self._report.step("Now you. Open a second PowerShell window, and paste these, one after the other.")
        for command, what_you_see in (
            (r"cd C:\Enclave", "The commands work only in this folder."),
            (_in_psql("SELECT seq, kind, result FROM audit_event ORDER BY seq"), "All entries."),
            (_in_psql(_CHANGE), "Refused: The audit log stays as it is."),
            (_in_psql("ALTER TABLE audit_event DISABLE TRIGGER USER"), "The guard is off."),
            (_in_psql(_CHANGE), "UPDATE 1. Now it is changed. You may take another number than 4."),
        ):
            self._report.say(command)
            self._report.say(f"  {what_you_see}")
        before = await self._whole_log()
        try:
            while True:
                hands.press_enter("When you have changed an entry, press Enter here")
                now = await self._whole_log()
                if now != before:
                    break
                self._report.say("The log is still as it was. Change an entry first.")
        except EOFError:
            self._report.say("I have no keyboard here, so I leave this step out.")
            self._report.say("Start it in a normal terminal window, without -T, to do it.")
            return
        changed = next(number for number in before | now if before.get(number) != now.get(number))
        found = (await self._verify())["first_break_seq"]
        self._report.came_out(
            found == changed, f"You changed number {changed}, and the check names number {found}"
        )

    async def _check_says(self, first_break: int | None) -> None:
        body = await self._verify()
        if body["ok"]:
            words = f"chain verified, {body['checked']} entries"
        else:
            words = f"the chain is broken at number {body['first_break_seq']}"
        self._report.came_out(body["first_break_seq"] == first_break, f"The check says: {words}")

    async def _verify(self) -> dict[str, Any]:
        answer = await self._browser.post("/audit/verify")
        if answer.status_code == 401:
            raise TimeoutError("After 30 minutes, the made-up owner is signed out. Please start once more")
        body: dict[str, Any] = answer.json()
        return body

    async def _sign_in(self, browser: Browser, password: str = PASSWORD, **code: str) -> httpx2.Response:
        path = "/auth/recovery-code" if "recovery_code" in code else "/auth/password"
        return await browser.post(path, {"email": EMAIL, "password": password, **code})

    async def _whole_log(self) -> dict[int, str]:
        """Each number with everything that its row holds, the smallest first."""
        async with connected(database.address("db_app_url")) as connection:
            rows = await connection.execute(text("SELECT seq, e::text FROM audit_event AS e ORDER BY seq"))
            return {seq: row for seq, row in rows}

    async def _with_the_strong_key(self, *commands: str) -> None:
        engine = make_engine(database.address("db_migrate_url"))
        async with engine.begin() as connection:
            for command in commands:
                await connection.execute(text(command))
        await engine.dispose()


_CHANGE = f"UPDATE audit_event SET result = 'changed by me' WHERE seq = {TO_HIDE}"


def _in_psql(command: str) -> str:
    """For PowerShell. It loses double quotes inside of others, so there must be none in the command."""
    return f'{TEST_DATABASE} "{command}"'
