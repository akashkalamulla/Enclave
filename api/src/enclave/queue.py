"""The queue: work that no request should wait for. It lives in Redis, and the worker does it (D38).

Only this file knows the library. A job is only a name, and what it needs stands in the database.
"""

import asyncio
from collections.abc import Awaitable, Callable, Coroutine, Mapping
from enum import StrEnum, auto
from typing import Any

from pydantic import SecretStr
from redis.asyncio import Redis
from taskiq.exceptions import SendTaskError
from taskiq.kicker import AsyncKicker
from taskiq.receiver import Receiver
from taskiq_redis import RedisStreamBroker

from enclave.errors import log_bug
from enclave.loops import until_it_works

# After that, a job is stopped
LONGEST_SECONDS = 100
# After that, its worker must be dead, and the job comes again. So it has to be more than LONGEST_SECONDS
LEFT_AFTER_SECONDS = 120
AT_ONCE = 5
# When the container of Redis is off, Docker needs 4 seconds to say so. Who gives up before that leaves the
# question behind, and the event loop of the server writes its end into the log, again and again
CONNECT_SECONDS = 10
# For one answer of Redis. More than the 2 seconds that the library waits there for the next job
ANSWER_SECONDS = 5
# When nobody does the jobs, Redis throws the oldest ones away
MOST_JOBS = 1000

_NAME = "enclave:jobs"
_NOTHING = "nothing"


class QueueJob(StrEnum):
    LOOK_FOR_ALERTS = auto()


class Queue:
    def __init__(self, redis_url: SecretStr) -> None:
        self._broker = RedisStreamBroker(
            redis_url.get_secret_value(),
            queue_name=_NAME,
            consumer_group_name="enclave",
            # Always the same name. Redis would keep a new one of each start for ever
            consumer_name="worker",
            # From the very first job, also when it is older than the first worker
            consumer_id="0",
            maxlen=MOST_JOBS,
            # One by one. So a job counts as taken only when it really begins
            xread_count=1,
            idle_timeout=round(LEFT_AFTER_SECONDS * 1000),
            # Who looks for left jobs takes a lock. When somebody is killed just then, it must open by itself
            unacknowledged_lock_timeout=10,
            socket_connect_timeout=CONNECT_SECONDS,
            socket_timeout=ANSWER_SECONDS,
        )

    async def put(self, job: QueueJob) -> None:
        """Hand over a job. An error when Redis does not take it, and that can take seconds.
        So never call it in a request."""
        await self._put(job)

    async def look_for_left_jobs(self) -> None:
        """Call it every minute. The library looks for the jobs of a killed worker only after a new job.
        So without this, they would stay there as long as nothing else happens."""
        await self._put(_NOTHING)

    async def work(self, jobs: Mapping[QueueJob, Callable[[], Awaitable[None]]]) -> None:
        """Do every job that comes. It ends only when it is cancelled.

        A job must do no harm when it runs twice. When it fails, it does not come again.
        """

        async def nothing() -> None: ...

        self._broker.register_task(nothing, _NOTHING)
        for name, work in jobs.items():
            self._broker.register_task(_guarded(name, work), name)
        await until_it_works("queue_failed", self._listen)

    async def close(self) -> None:
        await self._broker.shutdown()

    async def _put(self, name: str) -> None:
        try:
            await AsyncKicker(name, self._broker, labels={}).kiq()
        except SendTaskError as failed:
            # The library hides why: is Redis off, or is it the password?
            raise failed.__cause__ or failed from None

    async def _listen(self) -> None:
        await self._throw_broken_ones_away()
        await Receiver(self._broker, max_async_tasks=AT_ONCE).listen(asyncio.Event())

    async def _throw_broken_ones_away(self) -> None:
        """The library stops at a message without this field, and the left jobs behind it would never come."""
        async with Redis(connection_pool=self._broker.connection_pool) as redis:
            for number, fields in await redis.xrange(_NAME) or ():
                if number and b"data" not in (fields or ()):
                    await redis.xdel(_NAME, number)


def _guarded(name: str, work: Callable[[], Awaitable[None]]) -> Callable[[], Coroutine[Any, Any, None]]:
    async def job() -> None:
        try:
            async with asyncio.timeout(LONGEST_SECONDS):
                await work()
        except Exception as bug:
            log_bug(f"{name}_failed", bug)

    return job
