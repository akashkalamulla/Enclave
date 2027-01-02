"""News about an entry: nobody hears them before the saving, and no request waits for Redis (D38)."""

import asyncio
import json
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from dataclasses import asdict
from statistics import median

import database
import pytest
import redis_server
from browser import Browser
from fakes.door import Door
from fakes.phone import Phone
from fastapi import FastAPI
from helpers import PASSWORD, SETTINGS, Sql
from pydantic import SecretStr
from redis.asyncio import Redis
from signing_in import DONE, NEW_PASSWORD, NO, no, recover, sign_in
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from enclave import loops, news
from enclave.db import make_engine, make_sessions
from enclave.events import Actor, Kind, record_event
from enclave.logs import configure_logging
from enclave.main import create_app
from enclave.news import Announcer, News, hear

SIGNED_OUT = News(1, "signed_out", alert=False)


@pytest.fixture
def heard() -> list[News]:
    return []


@pytest.fixture
async def sessions(phone: Phone, heard: list[News]) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """The owner has finished the setup. What these sessions tell goes only into `heard`."""
    engine = make_engine(database.address("db_app_url"))
    yield make_sessions(engine, heard.append)
    await engine.dispose()


# Only after the saving


async def test_news_come_when_everything_is_saved(
    sessions: async_sessionmaker[AsyncSession], heard: list[News]
) -> None:
    async with sessions.begin() as session:
        await record_event(session, Kind.SIGNED_OUT, Actor.OWNER, None)
        await record_event(session, Kind.TRIPWIRE_FIRED, Actor.UNKNOWN, None)
        assert heard == []
    assert heard == [SIGNED_OUT, News(2, "tripwire_fired", alert=True)]


@pytest.mark.usefixtures("note")
async def test_what_was_not_saved_is_no_news(
    sessions: async_sessionmaker[AsyncSession], heard: list[News]
) -> None:
    with pytest.raises(ValueError):
        async with sessions.begin() as session:
            await record_event(session, Kind.SIGNED_IN, Actor.OWNER, None)
            raise ValueError
    with pytest.raises(IntegrityError):
        # Only the saving itself fails
        async with sessions.begin() as session:
            await session.execute(text("INSERT INTO note VALUES ('one'), ('one')"))
            await record_event(session, Kind.SIGNED_IN, Actor.OWNER, None)
    assert heard == []


async def test_what_was_not_written_is_no_news(
    sessions: async_sessionmaker[AsyncSession], heard: list[News]
) -> None:
    async with sessions.begin() as session:
        await record_event(session, Kind.TRIPWIRE_FIRED, Actor.UNKNOWN, None, only_if=False)
    assert heard == []


async def test_the_same_session_forgets_what_was_undone(
    sessions: async_sessionmaker[AsyncSession], heard: list[News]
) -> None:
    async with sessions() as session:
        await record_event(session, Kind.SIGNED_IN, Actor.OWNER, None)
        await session.rollback()
        await record_event(session, Kind.SIGNED_OUT, Actor.OWNER, None)
        await session.commit()
        await session.commit()
    assert heard == [SIGNED_OUT]


async def test_a_savepoint_is_not_the_saving(
    sessions: async_sessionmaker[AsyncSession], heard: list[News]
) -> None:
    async with sessions.begin() as session:
        async with session.begin_nested():
            await record_event(session, Kind.SIGNED_OUT, Actor.OWNER, None)
        assert heard == []
    assert heard == [SIGNED_OUT]


@pytest.mark.parametrize("way", ["the email is on", "no way to the owner"])
@pytest.mark.parametrize("switch", [True, False], ids=["switches on", "switches off"])
async def test_they_say_if_it_is_an_alert(
    switch: bool, way: str, sessions: async_sessionmaker[AsyncSession], heard: list[News], sql: Sql
) -> None:
    await sql("UPDATE alert_rule SET enabled = :switch", switch=switch)
    await sql("UPDATE alert_channel SET enabled = :on", on=way == "the email is on")
    for kind in Kind:
        async with sessions.begin() as session:
            await record_event(session, kind, Actor.OWNER, None)
    alerts = {seq for (seq,) in await sql("SELECT audit_seq FROM alert")}
    assert alerts and alerts != {one.seq for one in heard}
    assert heard == [News(seq, kind, alert=seq in alerts) for seq, kind in enumerate(Kind, start=1)]


# What Redis gets


@pytest.fixture
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(loops, "PAUSE_SECONDS", 0.05)


@pytest.fixture
async def line(redis: Redis) -> AsyncIterator[asyncio.Queue[object]]:
    """Everything that is said on the line for the live messages."""
    said: asyncio.Queue[object] = asyncio.Queue()

    async def listen() -> None:
        async for message in pubsub.listen():
            if message["type"] == "message":
                said.put_nowait(json.loads(message["data"]))

    async with redis.pubsub() as pubsub:
        await pubsub.subscribe("enclave-live-1")
        listener = asyncio.create_task(listen())
        yield said
        listener.cancel()
        await asyncio.wait({listener})


@pytest.fixture
async def announcer() -> AsyncIterator[Announcer]:
    announcer = Announcer(redis_server.address())
    at_work = asyncio.create_task(announcer.run())
    yield announcer
    at_work.cancel()
    with suppress(asyncio.CancelledError):
        await at_work


async def test_only_the_number_the_kind_and_yes_or_no(
    announcer: Announcer, line: asyncio.Queue[object], redis: Redis
) -> None:
    announcer.tell(News(12, Kind.SIGN_IN_REFUSED, alert=True))
    announcer.tell(News(13, Kind.SIGNED_OUT, alert=False))
    async with asyncio.timeout(3):
        assert await line.get() == {"seq": 12, "kind": "sign_in_refused", "alert": True}
        assert await line.get() == {"seq": 13, "kind": "signed_out", "alert": False}
    # Every entry wakes up the worker, also one without an alert. So each one is the same work for the server
    jobs = await redis.xrange("enclave:jobs") or []
    assert [json.loads((fields or {})[b"data"])["task_name"] for _, fields in jobs] == ["look_for_alerts"] * 2
    assert await redis.keys() == [b"enclave:jobs"]


@pytest.mark.usefixtures("quick")
async def test_what_waited_for_redis_comes_later_and_in_the_same_order(
    line: asyncio.Queue[object], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    configure_logging(SETTINGS)
    monkeypatch.setattr(news, "MOST_WAITING", 3)
    async with Door("redis", 6379) as door:
        announcer = Announcer(redis_server.address(host="127.0.0.1", port=door.port))
        await door.shut()
        at_work = asyncio.create_task(announcer.run())
        for seq in range(1, 6):
            announcer.tell(News(seq, Kind.SIGNED_IN, alert=True))
        await asyncio.sleep(0.5)
        await door.open()
        async with asyncio.timeout(3):
            # It must not fill the memory, so the oldest ones are gone
            assert [await line.get() for _ in range(3)] == [
                {"seq": seq, "kind": "signed_in", "alert": True} for seq in (3, 4, 5)
            ]
        announcer.tell(News(6, Kind.SIGNED_IN, alert=True))
        async with asyncio.timeout(3):
            assert await line.get() == {"seq": 6, "kind": "signed_in", "alert": True}
        at_work.cancel()
        await asyncio.wait({at_work})
    # About ten tries, and one line
    assert capsys.readouterr().out.count('"event": "news_failed"') == 1


# Who listens


@asynccontextmanager
async def somebody_listens(
    redis: Redis, url: SecretStr
) -> AsyncIterator[tuple[asyncio.Task[None], asyncio.Queue[News]]]:
    heard = asyncio.Queue[News]()
    listener = asyncio.create_task(hear(url, heard.put_nowait))

    await redis_server.until_listeners(redis, 1)
    yield listener, heard
    listener.cancel()
    await asyncio.wait({listener})


async def test_who_listens_hears_all_news(announcer: Announcer, redis: Redis) -> None:
    refused = News(12, Kind.SIGN_IN_REFUSED, alert=True)
    async with somebody_listens(redis, redis_server.address()) as (_, heard):
        announcer.tell(refused)
        announcer.tell(SIGNED_OUT)
        async with asyncio.timeout(3):
            assert [await heard.get(), await heard.get()] == [refused, SIGNED_OUT]


@pytest.mark.parametrize(
    "nonsense", ["", "hello", "{}", "[1]", '{"seq": "x", "kind": 1, "alert": 2}', b"\xff"]
)
async def test_nonsense_on_the_line_is_no_news(
    nonsense: str | bytes, announcer: Announcer, redis: Redis
) -> None:
    async with somebody_listens(redis, redis_server.address()) as (_, heard):
        await redis.publish("enclave-live-1", nonsense)
        announcer.tell(SIGNED_OUT)
        async with asyncio.timeout(3):
            assert await heard.get() == SIGNED_OUT


async def test_who_listens_sees_when_redis_falls_silent(
    redis: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(news, "SILENCE_SECONDS", 0.05)
    async with Door("redis", 6379) as door:
        url = redis_server.address(host="127.0.0.1", port=door.port)
        async with somebody_listens(redis, url) as (listener, heard):
            # When nothing happens, that is no error
            await asyncio.sleep(0.5)
            await redis.publish("enclave-live-1", json.dumps(asdict(SIGNED_OUT)))
            async with asyncio.timeout(3):
                assert await heard.get() == SIGNED_OUT
            door.jam()
            await asyncio.wait({listener}, timeout=3)
            assert isinstance(listener.exception(), TimeoutError)
            await door.open()


# No request waits for it


BAD = ["is off", "says nothing", "has another password"]


@pytest.fixture
async def redis_url(request: pytest.FixtureRequest, redis: Redis) -> AsyncIterator[SecretStr]:
    """For the server. A test can say what is wrong with it."""
    async with Door("redis", 6379) as door:
        behind_the_door = redis_server.address(host="127.0.0.1", port=door.port)
        match getattr(request, "param", "works"):
            case "works":
                yield redis_server.address()
            case "is off":
                await door.shut()
                yield behind_the_door
            case "says nothing":
                door.jam()
                yield behind_the_door
            case _:
                yield redis_server.address(password="wrong")


@pytest.mark.parametrize("redis_url", ["works", *BAD], indirect=True)
async def test_every_answer_is_the_same_and_every_alert_is_saved(
    app: FastAPI, phone: Phone, recovery_codes: list[str], sql: Sql
) -> None:
    owner, thief = Browser(app), Browser(app)
    assert await sign_in(owner, phone.code()) == DONE
    assert await sign_in(thief, phone.next_code(), password="wrong") == NO
    assert await recover(owner, recovery_codes[0]) == (200, {"next": "done", "codes_left": 9})
    for left in (3, 2, 1):
        assert await sign_in(thief, phone.wrong_code()) == no(left)
    assert await sign_in(owner, phone.next_code()) == NEW_PASSWORD
    answer = await owner.put("/security/password", {"new_password": f"{PASSWORD} 2"})
    assert (answer.status_code, answer.json()) == (200, {"next": "done"})
    assert (await owner.post("/auth/logout")).status_code == 204
    saved = await sql("SELECT kind FROM alert JOIN audit_event ON seq = audit_seq ORDER BY seq")
    assert [kind for (kind,) in saved] == [
        "signed_in",
        "sign_in_refused",
        "recovery_code_used",
        *["sign_in_refused"] * 2,
        "tripwire_fired",
        "signed_in",
        "password_changed",
    ]


@pytest.mark.usefixtures("phone")
@pytest.mark.parametrize("redis_url", BAD, indirect=True)
async def test_no_answer_comes_later(app: FastAPI) -> None:
    good = create_app(
        app.state.settings.model_copy(update={"redis_url": redis_server.address()}),
    )

    async def seconds(server: FastAPI) -> float:
        began = time.perf_counter()
        assert await sign_in(Browser(server), "123456", password="wrong") == NO
        return time.perf_counter() - began

    async with good.router.lifespan_context(good):
        both = [(await seconds(app), await seconds(good)) for _ in range(7)]
    with_a_bad_one, with_a_good_one = (median(times) for times in zip(*both, strict=True))
    assert with_a_bad_one < with_a_good_one + 0.05
