"""The password of the owner. Calculating its hash is slow on purpose, so that guessing is slow too."""

import asyncio
import base64
import unicodedata
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Self

from argon2 import PasswordHasher, extract_parameters
from argon2.exceptions import VerifyMismatchError
from pydantic import SecretStr

from enclave.errors import Busy

# docs/spec/02-security-model.md. The memory is in KiB, so this is 64 MiB
_HASHER = PasswordHasher(memory_cost=64 * 1024, time_cost=3, parallelism=4)

# Each calculation needs its own 64 MiB, so many sign-ins at once must not fill the memory
AT_WORK = 2
IN_LINE = 20


class Passwords:
    """The line for the slow calculations. They run in threads of their own, so all other requests go on."""

    def __init__(self) -> None:
        self._threads = ThreadPoolExecutor(AT_WORK, thread_name_prefix="passwords")
        self._taken: set[Place] = set()

    def take_place(self) -> Place:
        """One place for all calculations of one request: `with passwords.take_place() as place:`.

        `Busy` when the line is full. So a request hears that at the start, and never in the middle.
        """
        if len(self._taken) >= AT_WORK + IN_LINE:
            raise Busy
        place = Place(self._threads, self._taken)
        self._taken.add(place)
        return place

    def close(self) -> None:
        self._threads.shutdown()


class Place:
    """One place in the line of `Passwords`. Who waits here should not hold a connection to the database."""

    def __init__(self, threads: ThreadPoolExecutor, taken: set[Place]) -> None:
        self._threads = threads
        self._taken = taken

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *error: object) -> None:
        self.leave()

    def leave(self) -> None:
        """Now somebody else can have it. A second time changes nothing."""
        self._taken.discard(self)

    async def hash(self, text: SecretStr) -> str:
        """Each time another result, also for the same password. `fits` can read it."""
        return await self._calculate(lambda: _HASHER.hash(_letters(text)))

    async def fits(self, text: SecretStr, hashed: str) -> bool:
        """Takes the same time for yes and for no."""
        return await self._calculate(lambda: _fits(text, hashed))

    async def hash_like(self, text: SecretStr, example: str) -> str:
        """With the strength and the salt of the example. So the same text gives exactly the example.

        It finds one of ten recovery codes with one calculation and not with ten.
        """
        return await self._calculate(lambda: _hash_like(text, example))

    async def _calculate[T](self, work: Callable[[], T]) -> T:
        if self not in self._taken:
            raise RuntimeError("This place was given back already")
        return await asyncio.get_running_loop().run_in_executor(self._threads, work)


def _letters(text: SecretStr) -> str:
    # "é" can be one sign or two, and that depends on the device where somebody types it
    return unicodedata.normalize("NFC", text.get_secret_value())


def _fits(text: SecretStr, hashed: str) -> bool:
    try:
        return _HASHER.verify(hashed, _letters(text))
    except VerifyMismatchError:
        return False


def _hash_like(text: SecretStr, example: str) -> str:
    # An example is $argon2id$v=19$m=65536,t=3,p=4$SALT$HASH, and its base64 comes without the "=" at the end
    salt = example.split("$")[4]
    hasher = PasswordHasher.from_parameters(extract_parameters(example))
    return hasher.hash(_letters(text), salt=base64.b64decode(salt + "=" * (-len(salt) % 4)))
