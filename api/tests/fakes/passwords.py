"""Lets a test decide what happens while the server calculates."""

import asyncio
from collections.abc import Awaitable, Callable

from pydantic import SecretStr

from enclave.auth.passwords import Passwords, Place


class Interrupted(Passwords):
    """Something else happens exactly while the first hash is calculated. Then it goes on as always."""

    def __init__(self, meanwhile: Callable[[], Awaitable[object]]) -> None:
        super().__init__()
        self._meanwhile: Callable[[], Awaitable[object]] | None = meanwhile

    def take_place(self) -> Place:
        place = super().take_place()
        calculate = place.hash

        async def hash(text: SecretStr) -> str:
            if meanwhile := self._meanwhile:
                self._meanwhile = None
                await meanwhile()
            return await calculate(text)

        place.hash = hash  # type: ignore[method-assign]
        return place


class Held(Passwords):
    """Whoever wants to know if a password fits waits until the test says `go`."""

    def __init__(self) -> None:
        super().__init__()
        self.go = asyncio.Event()
        # So many have asked, also those that have gone on already
        self.asked = 0

    def take_place(self) -> Place:
        place = super().take_place()
        calculate = place.fits

        async def fits(text: SecretStr, hashed: str) -> bool:
            self.asked += 1
            await self.go.wait()
            return await calculate(text, hashed)

        place.fits = fits  # type: ignore[method-assign]
        return place

    async def until_asked(self, count: int) -> None:
        async with asyncio.timeout(10):
            while self.asked < count:  # noqa: ASYNC110
                await asyncio.sleep(0.01)
