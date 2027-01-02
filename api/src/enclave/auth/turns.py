"""Whose turn it is. A try waits here, in memory, and not in the database: who waits there keeps a connection,
and then a flood of tries would soon have all of them."""

import asyncio
from collections import Counter
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager

from enclave.errors import Busy

# So many are counted at the same time. One more is decided, and the one before it may still be saving.
# The other connections of `enclave.db` stay free for who is signed in
COUNTED_AT_ONCE = 4
# They wait to be counted. With those who are counted right now
MOST = 100
MOST_FROM_ONE_ADDRESS = 50


class Turns:
    """However many tries arrive together, the database sees only a few of them at a time."""

    def __init__(self) -> None:
        self._counting = asyncio.Semaphore(COUNTED_AT_ONCE)
        self._deciding = asyncio.Lock()
        self._inside: Counter[str] = Counter()

    @asynccontextmanager
    async def to_count(self, ip: str) -> AsyncIterator[None]:
        """Wait for a turn, and keep it until the end of the block. `Busy` when too many are here already."""
        if self._inside.total() >= MOST or self._inside[ip] >= MOST_FROM_ONE_ADDRESS:
            raise Busy
        self._inside[ip] += 1
        try:
            async with self._counting:
                yield
        finally:
            self._inside[ip] -= 1
            if not self._inside[ip]:
                # Otherwise the memory would grow with every new address
                del self._inside[ip]

    def to_decide(self) -> AbstractAsyncContextManager[None, None]:
        """One after the other: each of them changes the same rows, so more at once would only wait there.

        Ask for it before the first command of the request: who has a connection already would keep it while
        waiting here. And ask for it inside `counted_try`: then never more wait here than the line of the
        passwords has places.
        """
        return self._deciding
