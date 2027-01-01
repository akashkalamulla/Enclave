"""News: there is a new entry in the log. They wake up the worker, and the open pages hear them (D38).

Nobody may count on them. When Redis is off they come late, and some may get lost. What has really happened
stands in the database, and everybody who listens looks there now and then.
"""

import asyncio
import json
from collections.abc import Callable
from contextlib import suppress
from dataclasses import asdict, dataclass
from functools import partial
from urllib.parse import urlsplit

from pydantic import SecretStr, TypeAdapter, ValidationError
from redis.asyncio import Redis
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from enclave.loops import until_it_works
from enclave.queue import CONNECT_SECONDS, Queue, QueueJob

# While Redis is off. After that, the oldest ones are forgotten
MOST_WAITING = 1000
# Who listens asks after this time if Redis is still there
SILENCE_SECONDS = 10

_KEY = "news"


@dataclass(frozen=True)
class News:
    """All that may get into Redis about an entry."""

    seq: int
    kind: str
    alert: bool


def keep(session: AsyncSession, news: News) -> None:
    """Nobody hears them yet. The session tells them when everything in it is saved."""
    session.info.setdefault(_KEY, []).append(news)


def telling_session(tell: Callable[[News], None]) -> type[Session]:
    """A kind of session that calls `tell` after the saving. So nobody can forget it, or do it too early."""

    class TellingSession(Session): ...

    @event.listens_for(TellingSession, "after_commit")
    def saved(session: Session) -> None:
        # This comes after a savepoint too, and then it is not saved yet
        if not session.in_nested_transaction():
            for news in session.info.pop(_KEY, []):
                tell(news)

    @event.listens_for(TellingSession, "after_rollback")
    def undone(session: Session) -> None:
        session.info.pop(_KEY, None)

    return TellingSession


class Announcer:
    """Brings the news to Redis, in the background."""

    def __init__(self, redis_url: SecretStr) -> None:
        self._waiting = asyncio.Queue[News](MOST_WAITING)
        self._redis = _connection(redis_url)
        self._queue = Queue(redis_url)
        self._line = _line(redis_url)

    def tell(self, news: News) -> None:
        """It never waits, so a request may call it, whatever happens to Redis."""
        if self._waiting.full():
            self._waiting.get_nowait()
        self._waiting.put_nowait(news)

    async def run(self) -> None:
        """Bring all news to Redis, one after another. It ends only when it is cancelled."""
        try:
            while True:
                news = await self._waiting.get()
                await until_it_works("news_failed", partial(self._bring, news))
        finally:
            await self._redis.aclose()
            await self._queue.close()

    async def _bring(self, news: News) -> None:
        # For every entry, also for one without an alert. So each answer "no" is the same work for the server
        await self._queue.put(QueueJob.LOOK_FOR_ALERTS)
        await self._redis.publish(self._line, json.dumps(asdict(news)))


_FROM_REDIS = TypeAdapter(News)


async def hear(redis_url: SecretStr, tell: Callable[[News], None]) -> None:
    """Call `tell` for all news from now on. It ends only with an error, also when Redis has fallen silent."""
    async with _connection(redis_url) as redis, redis.pubsub() as line:
        await line.subscribe(_line(redis_url))
        has_asked = False
        while True:
            said = await line.get_message(timeout=SILENCE_SECONDS)
            if said is None:
                if has_asked:
                    raise TimeoutError
                await line.ping()
            elif said["type"] == "message":
                with suppress(ValidationError):
                    tell(_FROM_REDIS.validate_json(said["data"]))
            has_asked = said is None


def _connection(redis_url: SecretStr) -> Redis:
    return Redis.from_url(redis_url.get_secret_value(), socket_connect_timeout=CONNECT_SECONDS)


def _line(redis_url: SecretStr) -> str:
    """With the number in it. Redis does not separate live messages by it, so the tests would be heard too."""
    number = urlsplit(redis_url.get_secret_value()).path.removeprefix("/")
    return f"enclave-live-{number}"
