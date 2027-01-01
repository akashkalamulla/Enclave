"""An open page of Enclave: it listens to the live line, as the real one will (D38)."""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from browser import Browser
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed
from websockets.typing import Origin

# What it listens for comes at once. More is a mistake
SOON = 5


class Page:
    def __init__(self, line: ClientConnection) -> None:
        self._line = line

    async def hears(self) -> dict[str, Any]:
        """The next message."""
        try:
            async with asyncio.timeout(SOON):
                message: dict[str, Any] = json.loads(await self._line.recv())
        except TimeoutError:
            raise TimeoutError(f"The page has heard nothing for {SOON} seconds") from None
        return message

    async def hears_until_the_end(self) -> tuple[list[dict[str, Any]], tuple[int, str]]:
        """Everything that still comes, and then the number and the reason of the closing."""
        heard = []
        while True:
            try:
                heard.append(await self.hears())
            except ConnectionClosed as closed:
                assert closed.rcvd, "the line broke without a goodbye"
                return heard, (closed.rcvd.code, closed.rcvd.reason)

    async def says(self, text: str) -> None:
        await self._line.send(text)


@asynccontextmanager
async def open_page(
    server: str, browser: Browser, origin: str | None, path: str = "/ws"
) -> AsyncIterator[Page]:
    """`server` is its address, and `origin` is where the page comes from, as the browser would say it."""
    line = connect(
        f"{server.replace('http', 'ws', 1)}/api/v1{path}",
        origin=None if origin is None else Origin(origin),
        additional_headers={"Cookie": browser.cookie_header()},
    )
    async with line as connection:
        yield Page(connection)
