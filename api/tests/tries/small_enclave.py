"""A small Enclave for one part of a script: new empty tables, a server and a worker of its own, and a made-up
owner. So no part disturbs the next one."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import database
import httpx2
from browser import Browser
from fakes.passwords import Held
from fakes.phone import Clock, Phone
from tries.mail_worker import MailWorker
from tries.mailbox import Mailbox
from tries.report import Report
from tries.server import running_server

PASSWORD, NEW_PASSWORD, WRONG_PASSWORD = "only a test password", "another test password", "not the right one"
# Where the owner lives. An address that is only for examples
HOME = "203.0.113.7"


@asynccontextmanager
async def small_enclave(report: Report, mailbox: Mailbox) -> AsyncIterator[SmallEnclave]:
    """It runs as long as the block lasts. The setup is finished, and the owner is still signed in."""
    await database.rebuild()
    clock, passwords = Clock(), Held()
    # It holds nobody up here. It only counts who wants to know if a password fits
    passwords.go.set()
    with running_server(clock, passwords) as server:
        enclave = SmallEnclave(report, mailbox, server, clock, passwords)
        await enclave.set_up(clock)
        yield enclave


class SmallEnclave:
    def __init__(self, report: Report, mailbox: Mailbox, server: str, clock: Clock, passwords: Held) -> None:
        self.report = report
        self.worker = MailWorker(report, mailbox)
        # Its address
        self.server = server
        self.owner = Browser(server, HOME)
        # These two come with the setup
        self.phone: Phone
        self.recovery_codes: list[str] = []
        self._email = mailbox.address
        self._password = PASSWORD
        self._passwords = passwords

    async def set_up(self, clock: Clock) -> None:
        self.report.step("I make a small new Enclave for this part. A made-up owner does the setup.")
        await self.owner.post("/setup", {"email": self._email, "password": PASSWORD})
        self.phone = Phone((await self.owner.post("/security/totp")).json()["key"], clock)
        finished = await self.owner.post("/security/totp/confirm", {"code": self.phone.code()})
        self.report.answered(finished, "200", "The setup is finished")
        self.recovery_codes = finished.json()["recovery_codes"]

    @property
    def calculated(self) -> int:
        """So often, somebody wanted to know if a password fits."""
        return self._passwords.asked

    def browser(self, ip: str | None = None) -> Browser:
        """Somebody who is not signed in. Without `ip`, from an address that nobody else has."""
        return Browser(self.server, ip)

    async def sign_in(self, browser: Browser, code: str) -> httpx2.Response:
        """With the right password."""
        fields = {"email": self._email, "password": self._password, "code": code}
        return await browser.post("/auth/password", fields)

    async def guess(self, ip: str) -> httpx2.Response:
        """Somebody at this address types a wrong password."""
        fields = {"email": self._email, "password": WRONG_PASSWORD, "code": "123456"}
        return await self.browser(ip).post("/auth/password", fields)

    async def use_recovery_code(self, browser: Browser) -> httpx2.Response:
        """With the right password, and the next code of the list."""
        code = self.recovery_codes.pop(0)
        fields = {"email": self._email, "password": self._password, "recovery_code": code}
        return await browser.post("/auth/recovery-code", fields)

    async def choose_new_password(self, browser: Browser) -> httpx2.Response:
        self._password = NEW_PASSWORD
        return await browser.put("/security/password", {"new_password": NEW_PASSWORD})
