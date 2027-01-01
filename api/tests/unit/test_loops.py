"""Loops that go on for ever: no error ends them, and only a real stop does."""

import asyncio
import json
from collections.abc import Callable

import pytest
from helpers import SETTINGS

from enclave import loops
from enclave.logs import configure_logging
from enclave.loops import in_the_background, start_every, until_it_works


@pytest.fixture(autouse=True)
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    configure_logging(SETTINGS)
    monkeypatch.setattr(loops, "PAUSE_SECONDS", 0.01)


def kinds(capsys: pytest.CaptureFixture[str]) -> list[str]:
    """Which errors stand in the log."""
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert all(line["event"] == "part_failed" and line["ref"].startswith("E-") for line in lines)
    return [line["kind"] for line in lines]


class Step:
    """Each time it does the next thing from the list, and the last one for ever."""

    def __init__(self, *does: Callable[[], None]) -> None:
        self._does = list(does)
        self.times = 0

    async def __call__(self) -> None:
        self.times += 1
        do = self._does.pop(0) if len(self._does) > 1 else self._does[0]
        do()


def works() -> None: ...


def is_refused() -> None:
    raise ConnectionRefusedError("holiday.jpg")


def is_silent() -> None:
    raise TimeoutError


# Until it works


async def test_it_tries_again_until_it_works(capsys: pytest.CaptureFixture[str]) -> None:
    step = Step(is_refused, is_refused, is_refused, works)
    await until_it_works("part_failed", step)
    assert step.times == 4
    # Nobody needs the same line every second for a whole night
    assert kinds(capsys) == ["ConnectionRefusedError"]


async def test_another_error_gets_its_own_line(capsys: pytest.CaptureFixture[str]) -> None:
    await until_it_works("part_failed", Step(is_refused, is_silent, is_silent, is_refused, works))
    assert kinds(capsys) == ["ConnectionRefusedError", "TimeoutError", "ConnectionRefusedError"]


async def test_the_same_error_after_a_good_hour_is_a_new_one(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(loops, "GOOD_SECONDS", 0)
    await until_it_works("part_failed", Step(is_refused, is_refused, works))
    assert kinds(capsys) == ["ConnectionRefusedError"] * 2


async def test_a_stop_ends_it_also_when_an_error_comes_out_of_the_stop() -> None:
    """A library can do that. Without a second look, the loop would then go on for ever."""
    began = asyncio.Event()

    async def turns_it_into_an_error() -> None:
        began.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            raise ConnectionError from None

    loop = asyncio.create_task(until_it_works("part_failed", turns_it_into_an_error))
    await began.wait()
    loop.cancel()
    await asyncio.wait({loop}, timeout=1)
    assert loop.cancelled()


# Every few seconds


async def test_it_starts_again_also_while_an_older_one_still_works() -> None:
    at_work = 0
    three = asyncio.Event()

    async def slow() -> None:
        nonlocal at_work
        at_work += 1
        if at_work == 3:
            three.set()
        await asyncio.Event().wait()

    loop = asyncio.create_task(start_every(0.01, "part_failed", slow))
    async with asyncio.timeout(1):
        await three.wait()
    loop.cancel()
    await asyncio.wait({loop}, timeout=1)
    assert loop.cancelled()


async def test_an_error_does_not_end_it_and_says_so_once(capsys: pytest.CaptureFixture[str]) -> None:
    goes_on = asyncio.Event()
    step = Step(is_refused, is_refused, works, is_refused, goes_on.set)
    loop = asyncio.create_task(start_every(0.01, "part_failed", step))
    async with asyncio.timeout(1):
        await goes_on.wait()
    loop.cancel()
    await asyncio.wait({loop})
    # It worked in between, so the second one is a new one
    assert kinds(capsys) == ["ConnectionRefusedError"] * 2


async def test_somebody_can_wake_it_up_but_not_too_often(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(loops, "AT_LEAST_SECONDS", 0.2)
    wake_up = asyncio.Event()
    step = Step(works)
    loop = asyncio.create_task(start_every(60, "part_failed", step, wake_up))
    await asyncio.sleep(0.05)
    assert step.times == 1, "the first one comes at once"
    for _ in range(100):
        wake_up.set()
        await asyncio.sleep(0)
    await asyncio.sleep(0.05)
    assert step.times == 1
    await asyncio.sleep(0.2)
    assert step.times == 2, "100 calls are one more run"
    await asyncio.sleep(0.3)
    assert step.times == 2
    wake_up.set()
    await asyncio.sleep(0.05)
    assert step.times == 3, "after a quiet time it comes at once"
    loop.cancel()
    await asyncio.wait({loop})


# As long as a block lasts


async def test_it_works_in_the_background_until_the_block_ends() -> None:
    steps: list[str] = []

    async def work() -> None:
        steps.append("began")
        try:
            await asyncio.Event().wait()
        finally:
            await asyncio.sleep(0.01)
            steps.append("ended")

    with pytest.raises(ValueError):
        async with in_the_background(work):
            await asyncio.sleep(0)
            assert steps == ["began"]
            raise ValueError
    # It had the time to clean up
    assert steps == ["began", "ended"]
