"""The worker of a script, and the emails that it sends. Its clock can jump, so nobody has to wait."""

from contextlib import AbstractAsyncContextManager, suppress
from datetime import timedelta
from functools import partial

from fakes.clock import WorkerClock
from helpers import until
from tries.looking import one_value
from tries.mailbox import Email, Mailbox
from tries.report import Report
from worker import running_worker, worker_settings

from enclave.worker.clock import TimedWork

# For an email. The worker looks by itself every 5 seconds
PATIENCE = 10.0
# An email that may go out is there sooner
A_MOMENT = 2.0


class MailWorker:
    def __init__(self, report: Report, mailbox: Mailbox) -> None:
        self._report = report
        self._mailbox = mailbox
        # The real test mailbox, so the owner can read everything there
        self._settings = worker_settings("smtp://mailpit:1025")
        self.zone = self._settings.owner_timezone
        self.now = WorkerClock()

    def works(self, *more: TimedWork) -> AbstractAsyncContextManager[None]:
        """As long as the block lasts."""
        return running_worker(self._settings, self.now, more)

    def goes_by(self, much: timedelta, words: str) -> None:
        self._report.say(words)
        self.now.forward(much)

    async def an_email_comes(self, subject: str, *sentences: str, show_all: bool = False) -> None:
        email = await self.next_email()
        if not email:
            self._report.came_out(False, f"No email has come. It should be: {subject}")
            return
        self._report.came_out(email.subject == subject, f"An email: {email.subject}")
        for sentence in sentences:
            self._report.came_out(sentence in email.text, f"  It says: {sentence}")
        for line in email.text.splitlines() if show_all else ():
            self._report.say(f"  | {line}")

    async def no_email_comes(self, why: str) -> None:
        if email := await self._mailbox.next_one(A_MOMENT):
            self._report.came_out(False, f"An email that should not come now: {email.subject}")
        else:
            self._report.came_out(True, f"No email: {why}")

    async def next_email(self) -> Email | None:
        email = await self._mailbox.next_one(PATIENCE)
        if email:
            # The mailbox has it, but the worker must still write that down. If its clock jumps before that,
            # or somebody switches it off, the email comes twice
            on_its_way = "SELECT FROM alert_delivery WHERE attempts > 0 AND delivered_at IS NULL"
            await until(partial(one_value, f"SELECT NOT EXISTS ({on_its_way})"))
        return email

    async def has_run(self, job: str, times: int) -> None:
        """Wait until so many runs are written down. Before that, nobody may switch the worker off."""
        noted = f"SELECT run = {times} AND running_until IS NULL FROM timed_job WHERE name = '{job}'"
        with suppress(TimeoutError):
            await until(partial(one_value, noted), PATIENCE)


async def look_into_the_mailbox(mailbox: Mailbox, report: Report) -> None:
    """The last step of a script that sends emails."""
    report.step("Now you: open http://localhost:8025 in your browser.")
    report.say(f"The newest emails there are from this run, all to {mailbox.address}")
    report.came_out(await mailbox.next_one(A_MOMENT) is None, "No other email has come, and none came twice")
    report.say("Read some of them. None holds a link, a password, a code or an email address.")
