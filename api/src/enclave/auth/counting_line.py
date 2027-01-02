"""The line in front of the counting of tries. It stands in memory, so who waits there needs no connection
to the database."""

import asyncio
from collections import Counter
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from enclave.errors import Busy

# So many count at the same time. The other connections of `enclave.db` stay free for who is signed in
AT_ONCE = 4
# With those who count right now
MOST = 100
MOST_FROM_ONE_ADDRESS = 50


class CountingLine:
    """However many tries arrive together, the database sees only a few of them at a time."""

    def __init__(self) -> None:
        self._turns = asyncio.Semaphore(AT_ONCE)
        self._inside: Counter[str] = Counter()

    @asynccontextmanager
    async def turn(self, ip: str) -> AsyncIterator[None]:
        """Wait for a turn, and keep it until the end of the block. `Busy` when too many are here already."""
        if self._inside.total() >= MOST or self._inside[ip] >= MOST_FROM_ONE_ADDRESS:
            raise Busy
        self._inside[ip] += 1
        try:
            async with self._turns:
                yield
        finally:
            self._inside[ip] -= 1
            if not self._inside[ip]:
                # Otherwise the memory would grow with every new address
                del self._inside[ip]
