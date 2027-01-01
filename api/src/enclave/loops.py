"""For everything that works at the same time. Loops in the background go on after an error, and the log
stays readable."""

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from typing import Any

from enclave.errors import error_ref, log_bug

type Work = Callable[[], Awaitable[None]]

# After an error. Otherwise a broken part would keep the whole PC busy
PAUSE_SECONDS = 1
# What has worked for so long was fine. So an error after that is a new one
GOOD_SECONDS = 60
# Between two starts, also when somebody asks again and again
AT_LEAST_SECONDS = 1


async def until_it_works(event: str, step: Work) -> None:
    """Try it again and again. Without an error this returns, otherwise it ends only when it is cancelled.

    `event` is the name of an error in the log.
    """
    trouble = _Trouble(event)
    while True:
        began = time.monotonic()
        try:
            await step()
            return
        except Exception as bug:
            if time.monotonic() - began >= GOOD_SECONDS:
                trouble.over()
            trouble.note(bug)
        # Some libraries make an error of their own out of a cancel. It must end this loop anyway
        if is_cancelled():
            raise asyncio.CancelledError
        await asyncio.sleep(PAUSE_SECONDS)


async def start_every(seconds: float, event: str, work: Work, wake_up: asyncio.Event | None = None) -> None:
    """Start it now, then every few seconds, and as soon as somebody sets `wake_up`.

    It does not wait for the older ones, so a slow one holds no other one up. It ends only when it is
    cancelled. `event` is the name of an error in the log.
    """
    trouble = _Trouble(event)
    wake_up = wake_up or asyncio.Event()
    at_least = min(AT_LEAST_SECONDS, seconds)

    async def one() -> None:
        try:
            await work()
        except Exception as bug:
            trouble.note(bug)
        else:
            trouble.over()

    async with asyncio.TaskGroup() as at_work:
        while True:
            wake_up.clear()
            at_work.create_task(one())
            await asyncio.sleep(at_least)
            await comes(wake_up, seconds - at_least)


@asynccontextmanager
async def in_the_background(work: Work) -> AsyncIterator[None]:
    """It works as long as the block lasts."""
    at_work = asyncio.ensure_future(work())
    try:
        yield
    finally:
        await stop(at_work)


async def first_of(*works: Work) -> None:
    """All of them at the same time, until the first one is done. Then the others are cancelled."""
    at_work = [asyncio.ensure_future(work()) for work in works]
    try:
        done, _ = await asyncio.wait(at_work, return_when=asyncio.FIRST_COMPLETED)
    finally:
        await stop(*at_work)
    for one in done:
        one.result()


async def stop(*tasks: asyncio.Future[Any], seconds: float | None = None) -> None:
    """Cancel them, and give them time to clean up, but not more than so many seconds.

    An error that comes out of the stop itself says nothing, so it is dropped. The error of a task that had
    already ended is not: Python writes it into the log, as long as nobody cancels that task.
    """
    at_work = {task for task in tasks if not task.done()}
    for task in at_work:
        task.add_done_callback(_look_at_its_error)
        task.cancel()
    if at_work:
        await asyncio.wait(at_work, timeout=seconds)


async def within[T](seconds: float, work: Awaitable[T]) -> T:
    """Its answer, or TimeoutError. Then it is told to stop, but not waited for: a connection that hangs
    also takes its time to close."""
    at_work = asyncio.ensure_future(work)
    at_work.add_done_callback(_look_at_its_error)
    try:
        done, _ = await asyncio.wait({at_work}, timeout=seconds)
        if not done:
            raise TimeoutError
        return at_work.result()
    finally:
        at_work.cancel()


def _look_at_its_error(done: asyncio.Future[Any]) -> None:
    # Otherwise Python complains in the log, much later, that nobody did
    if not done.cancelled():
        done.exception()


def is_cancelled() -> bool:
    """Has somebody cancelled this task?"""
    this = asyncio.current_task()
    return this is not None and this.cancelling() > 0


async def comes(event: asyncio.Event, seconds: float) -> bool:
    """Wait for it, but not longer. Did it come?"""
    with suppress(TimeoutError):
        async with asyncio.timeout(seconds):
            await event.wait()
    return event.is_set()


class _Trouble:
    """Writes errors into the log. When the database is off for a whole night, one line is enough."""

    def __init__(self, event: str) -> None:
        self._event = event
        self._last: str | None = None

    def note(self, bug: Exception) -> None:
        ref = error_ref(bug)
        if ref != self._last:
            log_bug(self._event, bug)
        self._last = ref

    def over(self) -> None:
        self._last = None
