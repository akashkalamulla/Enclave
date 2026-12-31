"""A door between the server and the database. A test can shut it or jam it, and open it again."""

import asyncio
from contextlib import suppress
from types import TracebackType
from typing import Self


class Door:
    def __init__(self, host: str, port: int) -> None:
        self._behind = (host, port)
        self._server: asyncio.Server | None = None
        self._visitors: set[asyncio.StreamWriter] = set()
        self._passes = asyncio.Event()
        self.port = 0

    async def __aenter__(self) -> Self:
        await self.open()
        return self

    async def __aexit__(
        self, kind: type[BaseException] | None, error: BaseException | None, place: TracebackType | None
    ) -> None:
        await self.shut()

    async def open(self) -> None:
        """Everything goes through, also what waited in front of a jammed door."""
        self._passes.set()
        if self._server is None:
            self._server = await asyncio.start_server(self._visit, "127.0.0.1", self.port)
            self.port = self._server.sockets[0].getsockname()[1]

    async def shut(self) -> None:
        """The database is gone: open connections break, and new ones are refused."""
        if self._server:
            self._server.close()
            self._server = None
        for writer in self._visitors:
            writer.transport.abort()

    def jam(self) -> None:
        """The database hangs: it takes connections, but never says a word."""
        self._passes.clear()

    async def _visit(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        behind_reader, behind_writer = await asyncio.open_connection(*self._behind)
        both = {writer, behind_writer}
        self._visitors |= both
        await asyncio.gather(self._carry(reader, behind_writer), self._carry(behind_reader, writer))
        self._visitors -= both

    async def _carry(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        with suppress(ConnectionError):
            while data := await reader.read(65536):
                await self._passes.wait()
                writer.write(data)
                await writer.drain()
        writer.close()
