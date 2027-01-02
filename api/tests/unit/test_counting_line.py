"""The line in front of the counting: a flood of tries never takes all connections to the database."""

import asyncio

import pytest

from enclave.auth.counting_line import CountingLine
from enclave.errors import Busy

ONE, TWO, THREE = "203.0.113.7", "203.0.113.8", "203.0.113.9"


class Visitors:
    """They all want a turn. Who gets one keeps it until `go`."""

    def __init__(self) -> None:
        self.line = CountingLine()
        self.go = asyncio.Event()
        self.at_work = self.most_at_work = 0
        self._all: list[asyncio.Task[None]] = []

    async def come(self, count: int, ip: str) -> int:
        """So many more from this address. The answer: how many of them were sent away at once."""
        new = [asyncio.create_task(self._one(ip)) for _ in range(count)]
        self._all += new
        # Each one has run up to its first wait
        await asyncio.sleep(0)
        return sum(isinstance(one.exception(), Busy) for one in new if one.done())

    async def _one(self, ip: str) -> None:
        async with self.line.turn(ip):
            self.at_work += 1
            self.most_at_work = max(self.most_at_work, self.at_work)
            await self.go.wait()
            self.at_work -= 1

    async def go_away(self) -> None:
        for one in self._all:
            one.cancel()
        await asyncio.wait(self._all)

    async def finish(self) -> None:
        self.go.set()
        await asyncio.wait(self._all)


@pytest.fixture
def visitors() -> Visitors:
    return Visitors()


async def test_never_more_than_four_have_their_turn(visitors: Visitors) -> None:
    assert await visitors.come(20, ONE) == 0
    assert visitors.at_work == 4
    await visitors.finish()
    assert (visitors.at_work, visitors.most_at_work) == (0, 4)


async def test_number_51_of_one_address_is_sent_away_and_another_address_is_not(visitors: Visitors) -> None:
    assert await visitors.come(51, ONE) == 1
    assert await visitors.come(1, TWO) == 0


async def test_number_101_is_sent_away_wherever_it_comes_from(visitors: Visitors) -> None:
    assert await visitors.come(50, ONE) == 0
    assert await visitors.come(50, TWO) == 0
    assert await visitors.come(1, THREE) == 1
    await visitors.finish()
    assert await visitors.come(50, THREE) == 0


async def test_who_goes_away_gives_the_place_back(visitors: Visitors) -> None:
    for _ in range(2):
        assert await visitors.come(50, ONE) == 0
        await visitors.go_away()


async def test_an_error_gives_the_turn_back(visitors: Visitors) -> None:
    for _ in range(50 + 1):
        with pytest.raises(OSError):
            async with visitors.line.turn(ONE):
                raise OSError
    assert await visitors.come(1, ONE) == 0


async def test_it_does_not_remember_who_was_there() -> None:
    """Otherwise very many addresses would fill the memory."""
    line = CountingLine()
    for number in range(1000):
        async with line.turn(f"address {number}"):
            pass
    assert len(line._inside) == 0
