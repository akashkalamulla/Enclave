"""A mail server for tests. A test tells it what to do, also what a real one does only on a bad day."""

import asyncio
from contextlib import suppress
from email import message_from_bytes, policy
from email.message import EmailMessage
from enum import Enum, auto
from types import TracebackType
from typing import Self


class Does(Enum):
    TAKES_IT = auto()

    # Before there is an email
    SAYS_NOTHING = auto()
    IS_BUSY = auto()
    REFUSES_THE_ADDRESS = auto()

    # When it has read the email
    REFUSES_IT = auto()
    HANGS_UP = auto()
    # Waits until the test calls `go_on`
    HOLDS_IT = auto()

    # It has taken the email, but nobody hears that
    TAKES_IT_AND_HANGS_UP = auto()
    TAKES_IT_AND_SAYS_NOTHING = auto()

    TAKES_IT_WITHOUT_A_GOODBYE = auto()


class FakeMailServer:
    def __init__(self) -> None:
        self.port = 0
        self.does = Does.TAKES_IT
        # What it does with an email that has this subject
        self.does_with: dict[str, Does] = {}
        self.received: list[EmailMessage] = []
        # To whom the envelopes went, like "anna@example.com". Only this decides who gets an email
        self.sent_to: list[str] = []
        self.connections = 0
        # The first word of each command, like "MAIL"
        self.heard: list[str] = []
        self.holds_one = asyncio.Event()
        self.took_one = asyncio.Event()
        self._goes_on = asyncio.Event()
        self._server: asyncio.Server | None = None
        self._visitors: set[asyncio.StreamWriter] = set()

    async def __aenter__(self) -> Self:
        await self.open()
        return self

    async def __aexit__(
        self, kind: type[BaseException] | None, error: BaseException | None, place: TracebackType | None
    ) -> None:
        self.go_on()
        self.shut()

    @property
    def subjects(self) -> list[str]:
        """Of all emails that it has taken, in this order."""
        return [email["Subject"] for email in self.received]

    async def open(self) -> None:
        """Always at the same port."""
        self._server = await asyncio.start_server(self._visit, "127.0.0.1", self.port)
        self.port = self._server.sockets[0].getsockname()[1]

    def shut(self) -> None:
        """It is off: open connections break, and new ones are refused."""
        if self._server:
            self._server.close()
            self._server = None
        for visitor in self._visitors:
            visitor.transport.abort()

    def go_on(self) -> None:
        self._goes_on.set()

    async def _visit(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.connections += 1
        self._visitors.add(writer)
        with suppress(ConnectionError):
            await self._talk(reader, writer)
        self._visitors.remove(writer)
        writer.close()

    async def _talk(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        async def say(words: str) -> None:
            writer.write(f"{words}\r\n".encode())
            await writer.drain()

        if self.does is Does.SAYS_NOTHING:
            await reader.read()
            return
        if self.does is Does.IS_BUSY:
            await say("421 too many visitors")
            return
        await say("220 fake.invalid")
        address = ""
        while line := (await reader.readline()).decode():
            word = line.split()[0].upper()
            self.heard.append(word)
            match word:
                case "EHLO":
                    await say("250-fake.invalid\r\n250 SMTPUTF8")
                case "RCPT":
                    address = line.strip().removeprefix("RCPT TO:<").removesuffix(">")
                    self.sent_to.append(address)
                    refused = self.does is Does.REFUSES_THE_ADDRESS
                    await say(f"550 5.1.1 nobody has this address: {address}" if refused else "250 fine")
                case "DATA":
                    await say("354 go on")
                    answer = await self._take(await self._read_email(reader))
                    match answer:
                        case Does.REFUSES_IT:
                            await say(f"554 5.7.1 not for this address: {address}")
                        case Does.HANGS_UP | Does.TAKES_IT_AND_HANGS_UP:
                            return
                        case Does.TAKES_IT_AND_SAYS_NOTHING:
                            await reader.read()
                            return
                        case _:
                            await say("250 taken")
                case "QUIT":
                    if self.does is Does.TAKES_IT_WITHOUT_A_GOODBYE:
                        await reader.read()
                    await say("221 goodbye")
                    return
                case _:
                    await say("250 fine")

    async def _read_email(self, reader: asyncio.StreamReader) -> EmailMessage:
        lines = []
        while (line := await reader.readline()) != b".\r\n":
            # A dot at the start of a line is sent twice, because a dot alone is the end.
            # And on the way, a line ends with two signs
            lines.append(line.removeprefix(b".").replace(b"\r\n", b"\n"))
        return message_from_bytes(b"".join(lines), policy=policy.default)

    async def _take(self, email: EmailMessage) -> Does:
        does = self.does_with.get(email["Subject"], self.does)
        if does is Does.HOLDS_IT:
            self.holds_one.set()
            await self._goes_on.wait()
        if does not in (Does.REFUSES_IT, Does.HANGS_UP):
            self.received.append(email)
            self.took_one.set()
        return does
