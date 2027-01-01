"""Starts each timed job when it is due. What was missed while the PC slept runs once (D38)."""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import NamedTuple

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from enclave.errors import log_bug
from enclave.jobs import JobName, TimedJob, lock_job, note_failure, note_success
from enclave.waits import is_ahead, wait_after
from enclave.worker.plans import Plan, is_due

# A run takes its job for so long, and says so again and again. When it was killed, the job is soon free
TAKEN_FOR = timedelta(minutes=2)
SAY_SO_SECONDS = 30
# After a job has failed
WAITS = (timedelta(minutes=5), timedelta(minutes=15), timedelta(minutes=60))
# For a job that must stop. Docker gives the whole worker 10 seconds
STOP_SECONDS = 5


@dataclass(frozen=True)
class TimedWork:
    """A job and its plan. It must do no harm when it runs twice."""

    name: JobName
    plan: Plan
    # After that it is stopped, and counts as failed. Otherwise a job that hangs would run for ever
    longest: timedelta
    work: Callable[[], Awaitable[None]]


class _Run(NamedTuple):
    number: int
    began: datetime


class Clock:
    """The database decides who starts a job. So two clocks at the same moment never start it twice."""

    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        works: Sequence[TimedWork],
        now: Callable[[], datetime],
    ) -> None:
        self._sessions = sessions
        self._works = works
        self._now = now
        # After the PC has slept, the database thinks that nobody works on them any more. But we still do
        self._at_work: set[JobName] = set()

    async def tick(self) -> None:
        """Run each job that is due, until it ends. The next tick may come before that.

        An error gets out only when the database does not say what is due. Nothing has begun then.
        """
        async with self._sessions() as session:
            jobs = {job.name: job for job in await session.scalars(select(TimedJob))}
        now = self._now()
        async with asyncio.TaskGroup() as runs:
            for work in self._works:
                if _may_start(work.plan, jobs.get(work.name), now):
                    runs.create_task(self._run(work))

    async def _run(self, work: TimedWork) -> None:
        if work.name in self._at_work:
            return
        self._at_work.add(work.name)
        try:
            if run := await self._take(work):
                error = await self._at_work_on(work, run)
                await self._note(work, run, error)
        except Exception as bug:
            # The database is gone. So nobody knows how this run ended, and the job comes again
            log_bug("clock_failed", bug)
        finally:
            self._at_work.remove(work.name)

    async def _take(self, work: TimedWork) -> _Run | None:
        """None when another clock was faster."""
        async with self._sessions.begin() as session:
            job = await lock_job(session, work.name)
            now = self._now()
            if not _may_start(work.plan, job, now):
                return None
            job.running_until = now + TAKEN_FOR
            job.run += 1
            return _Run(job.run, began=now)

    async def _at_work_on(self, work: TimedWork, run: _Run) -> BaseException | None:
        """Do it, and say so as long as it takes. Returns why it failed, or None."""
        over = asyncio.Event()
        # It ends only when both have ended. So nobody takes the job again after `_note`
        async with asyncio.TaskGroup() as both:
            both.create_task(self._say_so(work.name, run, over))
            try:
                return await _outcome(work)
            finally:
                # A cancel alone is not enough: in the middle of a command, SQLAlchemy can make
                # an error of its own out of it. Then it would go on for ever
                over.set()

    async def _say_so(self, name: JobName, run: _Run, over: asyncio.Event) -> None:
        while not await _comes(over, SAY_SO_SECONDS):
            try:
                async with self._sessions.begin() as session:
                    await session.execute(
                        update(TimedJob)
                        .where(TimedJob.name == name, TimedJob.run == run.number)
                        .values(running_until=self._now() + TAKEN_FOR)
                    )
            except Exception as bug:
                # It can work the next time. And the job itself may not need the database at all
                log_bug("clock_failed", bug)

    async def _note(self, work: TimedWork, run: _Run, error: BaseException | None) -> None:
        """Write down how it ended."""
        if error:
            log_bug(f"{work.name}_failed", error)
        async with self._sessions.begin() as session:
            job = await lock_job(session, work.name)
            if job.run != run.number:
                # A newer run has begun while this one was away. Only that one counts
                return
            job.running_until = None
            if error:
                failures = job.failures + 1
                job.next_try_at = self._now() + wait_after(failures, WAITS)
                await note_failure(session, job, failures)
            else:
                job.last_run_at = run.began
                note_success(job)


def _may_start(plan: Plan, job: TimedJob | None, now: datetime) -> bool:
    if job is None:
        # Its row comes with its first run
        return is_due(plan, None, now)
    taken = job.running_until and is_ahead(job.running_until, TAKEN_FOR, now)
    must_wait = job.next_try_at and is_ahead(job.next_try_at, WAITS[-1], now)
    return not taken and not must_wait and is_due(plan, job.last_run_at, now)


async def _comes(event: asyncio.Event, seconds: float) -> bool:
    """Wait for it, but not longer. Did it come?"""
    with suppress(TimeoutError):
        async with asyncio.timeout(seconds):
            await event.wait()
    return event.is_set()


async def _outcome(work: TimedWork) -> BaseException | None:
    """Do the job, and say why it failed. It is over after its longest time, whatever the job does."""
    job = asyncio.ensure_future(work.work())
    try:
        await asyncio.wait({job}, timeout=work.longest.total_seconds())
        if not job.done():
            return TimeoutError()
        return asyncio.CancelledError() if job.cancelled() else job.exception()
    finally:
        # Too slow, or the worker itself must end now
        if not job.done():
            job.cancel()
            await asyncio.wait({job}, timeout=STOP_SECONDS)
