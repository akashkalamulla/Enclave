"""The queue: what somebody puts into it gets done, also when a worker is killed or Redis is gone (D38)."""

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import pytest
import redis_server
import uvloop
from fakes.door import Door
from helpers import SETTINGS
from redis.asyncio import Redis
from redis.exceptions import AuthenticationError, ConnectionError, TimeoutError

from enclave import loops
from enclave import queue as the_queue
from enclave.logs import configure_logging
from enclave.queue import Queue, QueueJob

LOOK = QueueJob.LOOK_FOR_ALERTS


class Looks:
    """Counts how often the job was done."""

    def __init__(self, does: Callable[[], Awaitable[None]] | None = None) -> None:
        self.times = 0
        self._does = does
        self._one_more = asyncio.Event()

    async def __call__(self) -> None:
        self.times += 1
        self._one_more.set()
        if self._does:
            await self._does()

    async def until(self, times: int, seconds: float = 5) -> None:
        async with asyncio.timeout(seconds):
            while self.times < times:
                self._one_more.clear()
                await self._one_more.wait()


@asynccontextmanager
async def at_work(queue: Queue, look: Looks) -> AsyncIterator[None]:
    """A worker, as long as the block lasts. The end is hard, like the end of a program."""
    worker = asyncio.create_task(queue.work({LOOK: look}))
    try:
        yield
        assert not worker.done()
    finally:
        worker.cancel()
        await asyncio.wait({worker})


@pytest.fixture(autouse=True)
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    configure_logging(SETTINGS)
    monkeypatch.setattr(loops, "PAUSE_SECONDS", 0.1)


@pytest.fixture
async def queue(redis: Redis) -> AsyncIterator[Queue]:
    queue = Queue(redis_server.address())
    yield queue
    await queue.close()


async def test_a_job_is_done_once(queue: Queue, redis: Redis) -> None:
    # Before the very first worker. Nobody has made the queue yet
    await queue.put(LOOK)
    look = Looks()
    async with at_work(queue, look):
        await look.until(1)
        await queue.put(LOOK)
        await queue.put(LOOK)
        await look.until(3)
    async with at_work(queue, look):
        await queue.put(LOOK)
        await look.until(4)
        await asyncio.sleep(0.2)
    assert look.times == 4
    assert await redis.xpending("enclave:jobs", "enclave") == {
        "pending": 0,
        "min": None,
        "max": None,
        "consumers": [],
    }


async def test_what_stands_in_redis(queue: Queue, redis: Redis) -> None:
    """Who can write into Redis must not be able to run code in Enclave. So: no pickle, and no results."""
    look = Looks()
    async with at_work(queue, look):
        await queue.put(LOOK)
        await look.until(1)
        await asyncio.sleep(0.1)
    assert await redis.keys() == [b"enclave:jobs"]
    ((_, job),) = await redis.xrange("enclave:jobs") or []
    message = json.loads((job or {}).pop(b"data"))
    assert job == {}
    assert message.pop("task_id")
    assert {name: value for name, value in message.items() if value} == {"task_name": "look_for_alerts"}


async def test_it_does_not_grow_for_ever(queue: Queue, redis: Redis) -> None:
    for _ in range(1300):
        await queue.put(LOOK)
    # Redis throws old ones away in blocks of 100
    assert 1000 <= await redis.xlen("enclave:jobs") <= 1100


async def test_the_job_of_a_killed_worker_comes_again_also_when_nothing_else_happens(
    queue: Queue, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(the_queue, "LEFT_AFTER_SECONDS", 0.3)
    killed_in_the_middle = Looks(asyncio.Event().wait)  # type: ignore[arg-type]
    first = Queue(redis_server.address())
    async with at_work(first, killed_in_the_middle):
        await first.put(LOOK)
        await killed_in_the_middle.until(1)
    await first.close()

    second = Queue(redis_server.address())
    look = Looks()
    async with at_work(second, look):
        await second.look_for_left_jobs()
        await asyncio.sleep(0.1)
        assert look.times == 0, "it could still be at work"
        await asyncio.sleep(0.3)
        await second.look_for_left_jobs()
        await look.until(1)
        await asyncio.sleep(0.5)
        await second.look_for_left_jobs()
        await asyncio.sleep(0.1)
    assert look.times == 1
    await second.close()


async def test_a_bug_in_a_job_gets_a_code_and_the_next_job_runs(
    queue: Queue, capsys: pytest.CaptureFixture[str]
) -> None:
    async def breaks() -> None:
        raise ValueError("holiday.jpg")

    look = Looks(breaks)
    async with at_work(queue, look):
        await queue.put(LOOK)
        await queue.put(LOOK)
        await look.until(2)
    log = capsys.readouterr().out
    assert '"kind": "ValueError"' in log and '"event": "look_for_alerts_failed"' in log
    assert '"ref": "E-' in log and "holiday" not in log


async def test_a_job_that_hangs_is_stopped(
    queue: Queue, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Before it counts as left behind. Otherwise it would run twice at the same time."""
    assert the_queue.LONGEST_SECONDS < the_queue.LEFT_AFTER_SECONDS
    monkeypatch.setattr(the_queue, "LONGEST_SECONDS", 0.1)
    look = Looks(asyncio.Event().wait)  # type: ignore[arg-type]
    async with at_work(queue, look):
        for _ in range(the_queue.AT_ONCE + 1):
            await queue.put(LOOK)
        await look.until(the_queue.AT_ONCE + 1)
    assert '"kind": "TimeoutError"' in capsys.readouterr().out


async def test_a_job_that_has_not_begun_is_not_taken_yet(queue: Queue, redis: Redis) -> None:
    """Redis counts from there when a job was left behind. In a long queue, that would be too early."""
    for _ in range(the_queue.AT_ONCE + 3):
        await queue.put(LOOK)
    look = Looks(asyncio.Event().wait)  # type: ignore[arg-type]
    async with at_work(queue, look):
        await look.until(the_queue.AT_ONCE)
        await asyncio.sleep(0.1)
        assert look.times == (await redis.xpending("enclave:jobs", "enclave"))["pending"] == the_queue.AT_ONCE


@pytest.mark.parametrize(
    "fields",
    [{"data": "no json"}, {"data": '{"task_id": "1", "task_name": "nobody_knows_me"}'}, {"other": "1"}],
    ids=["no json", "an unknown job", "without our field"],
)
async def test_a_broken_message_stops_nothing(
    fields: dict[str, str], queue: Queue, redis: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(the_queue, "LEFT_AFTER_SECONDS", 0.2)
    look = Looks()
    queue = Queue(redis_server.address())
    await redis.xadd("enclave:jobs", fields)  # type: ignore[arg-type]
    await queue.put(LOOK)
    async with at_work(queue, look):
        await look.until(1)
        # It does not come back again and again either
        await asyncio.sleep(0.3)
        await queue.look_for_left_jobs()
        await asyncio.sleep(0.3)
        assert (await redis.xpending("enclave:jobs", "enclave"))["pending"] == 0
    await queue.close()


async def test_when_redis_comes_back_empty_the_next_job_runs(queue: Queue, redis: Redis) -> None:
    look = Looks()
    async with at_work(queue, look):
        await queue.put(LOOK)
        await look.until(1)
        await redis.flushdb()
        await queue.put(LOOK)
        await look.until(2)


async def test_when_redis_is_gone_and_back_the_next_job_runs(
    redis: Redis, capsys: pytest.CaptureFixture[str]
) -> None:
    async with Door("redis", 6379) as door:
        queue = Queue(redis_server.address(host="127.0.0.1", port=door.port))
        look = Looks()
        async with at_work(queue, look):
            await queue.put(LOOK)
            await look.until(1)
            await door.shut()
            with pytest.raises(ConnectionError):
                await queue.put(LOOK)
            await asyncio.sleep(1)
            await door.open()
            await asyncio.sleep(0.3)
            await queue.put(LOOK)
            await look.until(2)
        await queue.close()
    # About ten tries. But it says only that the connection broke, and that nobody answers
    assert 1 <= capsys.readouterr().out.count('"event": "queue_failed"') <= 2


async def test_a_redis_that_says_nothing_does_not_hold_anybody_for_ever(
    redis: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(the_queue, "ANSWER_SECONDS", 0.2)
    async with Door("redis", 6379) as door:
        door.jam()
        queue = Queue(redis_server.address(host="127.0.0.1", port=door.port))
        async with asyncio.timeout(2):
            with pytest.raises(TimeoutError):
                await queue.put(LOOK)
        await queue.close()


async def test_the_error_says_what_is_wrong_with_redis(redis: Redis) -> None:
    queue = Queue(redis_server.address(password="wrong"))
    with pytest.raises(AuthenticationError):
        await queue.put(LOOK)
    await queue.close()


def test_when_its_container_is_off_it_waits_for_the_answer_of_docker(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Docker can need 4 seconds to say that it does not know the name. Who gives up before that leaves
    the question behind, and the event loop of the server writes its end into the log, each time."""

    async def put() -> None:
        queue = Queue(redis_server.address(host="nobody-has-this-name"))
        with pytest.raises(ConnectionError):
            await queue.put(LOOK)
        await queue.close()

    with asyncio.Runner(loop_factory=uvloop.new_event_loop) as server:
        server.run(put())
    assert capsys.readouterr().out == ""
