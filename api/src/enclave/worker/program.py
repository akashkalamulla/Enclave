"""Puts the worker together: what Enclave does without a request (D38)."""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime, time, timedelta
from functools import partial

from enclave.alerts.mail import MailServer
from enclave.alerts.sending import SendingParts
from enclave.auth.old_rows import delete_old_rows
from enclave.auth.traces import write_joint_entry
from enclave.config import WorkerSettings
from enclave.db import make_engine, make_sessions
from enclave.jobs import JobName
from enclave.loops import is_cancelled, start_every
from enclave.news import Announcer
from enclave.queue import Queue, QueueJob
from enclave.worker import alive
from enclave.worker.clock import Clock, TimedWork
from enclave.worker.plans import Daily, Every
from enclave.worker.postman import Postman

TICK_SECONDS = 5


def utc_now() -> datetime:
    return datetime.now(UTC)


async def run_worker(
    settings: WorkerSettings, now: Callable[[], datetime] = utc_now, more: Sequence[TimedWork] = ()
) -> None:
    """It ends only when it is cancelled, or with an error when one of its parts has ended.

    `more` are timed jobs next to its own ones.
    """
    engine = make_engine(settings.db_app_url)
    announcer = Announcer(settings.redis_url)
    sessions = make_sessions(engine, announcer.tell)
    queue = Queue(settings.redis_url)
    mail = MailServer(settings.smtp_url)
    postman = Postman(SendingParts(sessions, mail, settings.owner_timezone, now))
    own = [
        TimedWork(
            JobName.LOOK_FOR_LEFT_JOBS,
            Every(minutes=1),
            longest=timedelta(minutes=1),
            work=queue.look_for_left_jobs,
        ),
        TimedWork(
            JobName.WRITE_JOINT_ENTRY,
            Every(minutes=5),
            longest=timedelta(minutes=1),
            work=partial(write_joint_entry, sessions),
        ),
        TimedWork(
            JobName.DELETE_OLD_ROWS,
            Daily(time(4), settings.owner_timezone),
            # After a flood there can be millions
            longest=timedelta(hours=1),
            work=partial(delete_old_rows, sessions),
        ),
    ]
    clock = Clock(sessions, [*own, *more], now)
    try:
        async with asyncio.TaskGroup() as parts:
            parts.create_task(_must_not_end(_keep_time(clock)))
            parts.create_task(_must_not_end(postman.run()))
            parts.create_task(_must_not_end(queue.work({QueueJob.LOOK_FOR_ALERTS: postman.look_now})))
            parts.create_task(_must_not_end(announcer.run()))
    finally:
        await queue.close()
        await engine.dispose()


async def _keep_time(clock: Clock) -> None:
    async def tick() -> None:
        await clock.tick()
        # The database has answered
        alive.note()

    await start_every(TICK_SECONDS, "clock_failed", tick)


async def _must_not_end(part: Awaitable[None]) -> None:
    """Without this, the other parts would go on, and the worker would look healthy."""
    try:
        await part
    except asyncio.CancelledError:
        if is_cancelled():
            raise
    raise RuntimeError("A part of the worker has ended")
