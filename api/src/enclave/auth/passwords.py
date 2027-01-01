"""The password of the owner. Calculating its hash is slow on purpose, so that guessing is slow too."""

import asyncio
import base64
import unicodedata
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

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
    """Calculates in threads of its own, so all other requests go on.

    `Busy` when the line is full. The caller should not hold a connection to the database while it waits here.
    """

    def __init__(self) -> None:
        self._threads = ThreadPoolExecutor(AT_WORK, thread_name_prefix="passwords")
        self._inside = 0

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

    def close(self) -> None:
        self._threads.shutdown()

    async def _calculate[T](self, work: Callable[[], T]) -> T:
        if self._inside >= AT_WORK + IN_LINE:
            raise Busy
        self._inside += 1
        try:
            return await asyncio.get_running_loop().run_in_executor(self._threads, work)
        finally:
            self._inside -= 1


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
