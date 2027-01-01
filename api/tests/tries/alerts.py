"""Feature 5: the worker and the alerts. Somebody tries to get in, and a made-up owner hears about it."""

import asyncio
import secrets
import time
from contextlib import AbstractAsyncContextManager, suppress
from datetime import datetime, timedelta
from functools import partial
from typing import cast

import database
import httpx2
from browser import Browser
from fakes.clock import WorkerClock
from fakes.phone import App, Clock
from helpers import SETTINGS, until
from page import Page, open_page
from sqlalchemy import text
from tries.looking import Enclave, connected
from tries.mailbox import Mailbox
from tries.report import Report, Step
from tries.server import running_server
from worker import running_worker, worker_settings

from enclave.jobs import JobName
from enclave.worker.clock import TimedWork
from enclave.worker.plans import Weekly

PASSWORD, NEW_PASSWORD, WRONG_PASSWORD = "only a test password", "another test password", "not the right one"
# For an email. The worker looks by itself every 5 seconds
PATIENCE = 10.0
# An email that may go out is there sooner
A_MOMENT = 2.0
# The worker looks every 5 seconds which job is due
UNTIL_THE_NEXT_LOOK = 6.0


def new_address() -> str:
    """Another one each time. So it does not matter what an older run has left in the mailbox."""
    return f"test-{secrets.token_hex(4)}@example.com"


def steps() -> list[Step]:
    enclave, mailbox = Enclave(), Mailbox(new_address())
    return [
        enclave.remember,
        partial(everything_about_the_alerts, mailbox),
        enclave.compare,
        partial(look_yourself, mailbox),
    ]


async def everything_about_the_alerts(mailbox: Mailbox, report: Report) -> None:
    await database.rebuild()
    phone_clock = Clock()
    with running_server(phone_clock) as address:
        story = Story(report, mailbox, address, phone_clock)
        async with story.worker():
            await story.the_setup()
            async with story.page() as page:
                await story.a_wrong_password(page)
                await story.ten_more(page)
        await story.a_recovery_code_without_the_worker()
        async with story.worker():
            await story.the_worker_is_back()
            async with story.page() as page:
                await story.the_right_password(page)
            await story.a_new_password()
        await story.a_missed_job()


class Story:
    """Plays the owner, the page that listens, and somebody who tries to get in."""

    def __init__(self, report: Report, mailbox: Mailbox, address: str, phone_clock: Clock) -> None:
        self._report = report
        self._mailbox = mailbox
        self._address = address
        self._phone_clock = phone_clock
        self._worker_clock = WorkerClock()
        # The real test mailbox, so the owner can read everything there
        self._settings = worker_settings("smtp://mailpit:1025")
        self._owner = Browser(address)
        self._app: App  # Comes with the setup
        self._recovery_codes: list[str] = []

    def worker(self, *more: TimedWork) -> AbstractAsyncContextManager[None]:
        """It works as long as the block lasts."""
        return running_worker(self._settings, self._worker_clock, more)

    def page(self) -> AbstractAsyncContextManager[Page]:
        """The owner has it open, and it listens."""
        return open_page(self._address, self._owner, SETTINGS.public_origin)

    async def the_setup(self) -> None:
        self._report.step(f"A made-up owner does the setup, with the address {self._mailbox.address}")
        await self._owner.post("/setup", {"email": self._mailbox.address, "password": PASSWORD})
        await self._no_email_comes("before the setup is finished, everybody can type an address there")
        self._app = App((await self._owner.post("/security/totp")).json()["key"], self._phone_clock)
        finished = await self._owner.post("/security/totp/confirm", {"code": self._app.code()})
        self._recovery_codes = finished.json()["recovery_codes"]
        await self._an_email_comes("Enclave is set up")

    async def a_wrong_password(self, page: Page) -> None:
        self._report.step("A page of Enclave is open and listens. Somebody types a wrong password.")
        await self._sign_in(password=WRONG_PASSWORD)
        answered = time.monotonic()
        heard = await page.hears()
        late = round((time.monotonic() - answered) * 1000)
        self._report.came_out(
            (heard["event"], heard["kind"]) == ("alert.new", "sign_in_refused"),
            f"The page hears it {late} ms after the answer: {heard}",
        )
        await self._an_email_comes("Wrong sign-in", show_all=True)

    async def ten_more(self, page: Page) -> None:
        self._report.step("Ten more wrong passwords.")
        for _ in range(10):
            await self._sign_in(password=WRONG_PASSWORD)
        heard = [(await page.hears())["kind"] for _ in range(10)]
        self._report.came_out(heard == ["sign_in_refused"] * 10, "The page hears all ten")
        await self._no_email_comes("they are collected, until the last email is 15 minutes old")
        self._goes_by(timedelta(minutes=15), "The clock of the worker goes 15 minutes on.")
        await self._an_email_comes("10 wrong sign-ins")

    async def a_recovery_code_without_the_worker(self) -> None:
        self._report.step("The worker is switched off. Somebody signs in with a recovery code.")
        fields = {"email": self._mailbox.address, "password": PASSWORD}
        code = {"recovery_code": self._recovery_codes[0]}
        answer = await Browser(self._address).post("/auth/recovery-code", fields | code)
        self._report.came_out(answer.status_code == 200, "Signing in works without the worker")
        await self._no_email_comes("nobody is there to send it. It waits in the database")
        self._goes_by(timedelta(hours=3), "Three hours later, the worker is switched on again.")

    async def the_worker_is_back(self) -> None:
        (newest,) = (await self._owner.get("/audit?limit=1")).json()["entries"]
        zone = self._settings.owner_timezone
        at = datetime.fromisoformat(newest["at"]).astimezone(zone)
        when = f"When: {at:%A}, {at.day} {at:%B %Y, %H:%M:%S} ({zone.key})"
        await self._an_email_comes("A recovery code was used", when)
        self._report.say("  That is when it happened, and not when the email went out.")

    async def the_right_password(self, page: Page) -> None:
        self._report.step("Somebody types a wrong password, and then the right one. They guess the code.")
        await self._sign_in(password=WRONG_PASSWORD)
        await self._an_email_comes("Wrong sign-in")
        self._report.say("Now the right password and a wrong code. It does not wait behind the last email:")
        await self._sign_in(code=self._app.wrong_code())
        await self._an_email_comes("Your right password, with a wrong code")
        self._report.say("Two more wrong codes. The first of them is collected. The other one is the third")
        self._report.say("in a row, and fires the tripwire. That never waits:")
        for _ in range(2):
            await self._sign_in(code=self._app.wrong_code())
        await self._an_email_comes("Somebody has your password", "So sign in now, and choose it yourself.")
        heard, (number, _) = await page.hears_until_the_end()
        events = [one["event"] for one in heard[-2:]]
        self._report.came_out(
            (events, number) == (["vault.lock_everywhere", "session.revoked"], 4401),
            f"The page hears {' and '.join(events)}, and its line is closed with the number {number}",
        )

    async def a_new_password(self) -> None:
        self._report.step("The owner signs in, and chooses a new password.")
        # The code from the setup is used, so the app must show the next one
        self._phone_clock.forward(30)
        await self._sign_in(self._owner, code=self._app.code())
        await self._an_email_comes("New sign-in", "So sign in now, and choose it yourself.")
        await self._owner.put("/security/password", {"new_password": NEW_PASSWORD})
        await self._an_email_comes("Your password was changed")
        self._goes_by(timedelta(minutes=15), "15 minutes later. The collected wrong code still waits.")
        await self._an_email_comes(
            "Your right password, with a wrong code",
            "Your password was changed after that. If you changed it, you have to do nothing.",
        )

    async def a_missed_job(self) -> None:
        self._report.step("A test job runs once a week. The worker is switched off for two weeks.")
        runs: list[datetime] = []

        async def work() -> None:
            runs.append(self._worker_clock())

        yesterday = self._worker_clock().astimezone(self._settings.owner_timezone) - timedelta(days=1)
        weekly = TimedWork(
            cast(JobName, "weekly_test"),
            Weekly(yesterday.weekday(), yesterday.time(), self._settings.owner_timezone),
            longest=timedelta(minutes=1),
            work=work,
        )
        async with self.worker(weekly):
            await self._has_run(weekly, 1)
            self._report.came_out(len(runs) == 1, "Before that, it runs for the first time")
        self._goes_by(timedelta(weeks=2), "Two weeks later, the worker is switched on again.")
        async with self.worker(weekly):
            await self._has_run(weekly, 2)
            self._report.came_out(len(runs) == 2, "The job was missed two times, and runs once")
            await asyncio.sleep(UNTIL_THE_NEXT_LOOK)
            self._report.came_out(len(runs) == 2, "The worker has looked again, and it does not run again")

    async def _sign_in(
        self, browser: Browser | None = None, *, password: str = PASSWORD, code: str = "123456"
    ) -> httpx2.Response:
        """Without a browser, it is somebody else."""
        fields = {"email": self._mailbox.address, "password": password, "code": code}
        return await (browser or Browser(self._address)).post("/auth/password", fields)

    def _goes_by(self, much: timedelta, words: str) -> None:
        self._report.say(words)
        self._worker_clock.forward(much)

    async def _an_email_comes(self, subject: str, *sentences: str, show_all: bool = False) -> None:
        email = await self._mailbox.next_one(PATIENCE)
        if not email:
            self._report.came_out(False, f"No email has come. It should be: {subject}")
            return
        self._report.came_out(email.subject == subject, f"An email: {email.subject}")
        for sentence in sentences:
            self._report.came_out(sentence in email.text, f"  It says: {sentence}")
        for line in email.text.splitlines() if show_all else ():
            self._report.say(f"  | {line}")
        # The mailbox has it, but the worker must still write that down. If its clock jumps before that,
        # or somebody switches it off, the email comes twice
        await until(
            partial(
                self._look,
                "SELECT NOT EXISTS (SELECT FROM alert_delivery WHERE attempts > 0 AND delivered_at IS NULL)",
            )
        )

    async def _no_email_comes(self, why: str) -> None:
        if email := await self._mailbox.next_one(A_MOMENT):
            self._report.came_out(False, f"An email that should not come now: {email.subject}")
        else:
            self._report.came_out(True, f"No email: {why}")

    async def _has_run(self, job: TimedWork, times: int) -> None:
        """Wait until so many runs are written down. Before that, nobody may switch the worker off."""
        noted = f"SELECT run = {times} AND running_until IS NULL FROM timed_job WHERE name = '{job.name}'"
        with suppress(TimeoutError):
            await until(partial(self._look, noted), PATIENCE)

    async def _look(self, question: str) -> object:
        async with connected(database.address("db_app_url")) as connection:
            return await connection.scalar(text(question))


async def look_yourself(mailbox: Mailbox, report: Report) -> None:
    report.step("Now you: open http://localhost:8025 in your browser.")
    report.say(f"The newest emails there are from this run, all to {mailbox.address}")
    report.came_out(await mailbox.next_one(A_MOMENT) is None, "No other email has come, and none came twice")
    report.say("Read some of them. None holds a link, a password, a code or an email address.")
