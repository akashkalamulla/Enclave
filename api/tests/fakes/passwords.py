"""Lets a test decide what happens while the server calculates."""

from collections.abc import Awaitable, Callable

from pydantic import SecretStr

from enclave.auth.passwords import Passwords


class Interrupted(Passwords):
    """Something else happens exactly while the first hash is calculated. Then it goes on as always."""

    def __init__(self, meanwhile: Callable[[], Awaitable[object]]) -> None:
        super().__init__()
        self._meanwhile: Callable[[], Awaitable[object]] | None = meanwhile

    async def hash(self, text: SecretStr) -> str:
        if meanwhile := self._meanwhile:
            self._meanwhile = None
            await meanwhile()
        return await super().hash(text)
