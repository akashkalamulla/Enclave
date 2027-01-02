"""Lets a test decide what happens while the server calculates."""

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

        place.hash = hash
        return place
