"""The live line: an open page hears at once what has happened, and never more than that (D38)."""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import database
import pytest
import redis_server
import uvicorn
from browser import Browser
from fakes.door import Door
from fakes.phone import Phone
from fastapi import FastAPI, WebSocket
from fastapi.routing import iter_route_contexts
from helpers import SETTINGS, Sql, happens, until
from page import Page, open_page
from pydantic import SecretStr
from redis.asyncio import Redis
from signing_in import NO, a_door_without_a_password, come_in, sign_in
from starlette.routing import WebSocketRoute
from starlette.types import Message
from websockets.exceptions import InvalidStatus

from enclave import live, loops
from enclave.events import Kind
from enclave.logs import configure_logging
from enclave.main import create_app

pytestmark = pytest.mark.usefixtures("phone")

ALERT, LOCK, SIGNED_OUT = json.loads(
    (Path(__file__).parents[1] / "examples" / "live_messages.json").read_text(encoding="utf-8")
)["messages"]
SESSION_ENDED = (4401, "")
OURS = SETTINGS.public_origin


@pytest.fixture
def redis_url(redis: Redis) -> SecretStr:
    """Here the server needs the real one."""
    return redis_server.address()


@pytest.fixture
def often(monkeypatch: pytest.MonkeyPatch) -> None:
    """The hub looks all the time, not only every 30 seconds."""
    monkeypatch.setattr(live, "CHECK_SECONDS", 0.05)
    monkeypatch.setattr(loops, "AT_LEAST_SECONDS", 0.05)


@pytest.fixture
def only_with_a_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    """The hub looks at once when it has a reason, and not by itself."""
    monkeypatch.setattr(live, "CHECK_SECONDS", 600)
    monkeypatch.setattr(loops, "AT_LEAST_SECONDS", 0.05)


async def the_looks_are_over() -> None:
    """A line that opens is a reason to look too. After this, only what happens next can be one."""
    await asyncio.sleep(0.2)


@asynccontextmanager
async def at_an_address(app: FastAPI) -> AsyncIterator[str]:
    """This server, for a real line."""
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, lifespan="off", log_config=None))
    runs = asyncio.create_task(server.serve())
    try:
        await until(lambda: asyncio.sleep(0, server.started))
        yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    finally:
        server.should_exit = True
        await runs


@pytest.fixture
async def app(app: FastAPI) -> FastAPI:
    return a_door_without_a_password(app)


@pytest.fixture
async def address(app: FastAPI, redis: Redis) -> AsyncIterator[str]:
    await redis_server.until_listeners(redis, 1)
    async with at_an_address(app) as address:
        yield address


@asynccontextmanager
async def another_server(redis: Redis, **settings: object) -> AsyncIterator[tuple[FastAPI, str]]:
    """Next to `app`, with other settings."""
    own = {"db_app_url": database.address("db_app_url"), "redis_url": redis_server.address(), **settings}
    app = a_door_without_a_password(create_app(SETTINGS.model_copy(update=own)))
    async with app.router.lifespan_context(app), at_an_address(app) as address:
        await redis_server.until_listeners(redis, 2)
        yield app, address


async def still_hears(page: Page, app: FastAPI) -> bool:
    await happens(app, Kind.TEST_ALERT)
    return bool((await page.hears())["kind"] == Kind.TEST_ALERT)


# Who gets in


async def refusal(
    address: str, browser: Browser, origin: str | None = OURS, path: str = "/ws"
) -> tuple[int, dict[str, Any]]:
    with pytest.raises(InvalidStatus) as no:
        async with open_page(address, browser, origin, path):
            pass
    answer = no.value.response
    assert answer.headers["Cache-Control"] == "no-store"
    return answer.status_code, json.loads(bytes(answer.body or b""))


async def test_without_a_cookie_there_is_no_line(app: FastAPI, address: str) -> None:
    assert await refusal(address, Browser(app)) == (401, {"code": "signed_out"})


@pytest.mark.parametrize(
    ("meanwhile", "status", "code"),
    [
        ("UPDATE session SET revoked_at = now()", 401, "signed_out"),
        ("UPDATE owner SET setup_finished_at = NULL", 403, "setup_not_finished"),
        ("UPDATE owner SET must_change_password = true", 403, "new_password_needed"),
    ],
    ids=["an ended session", "in the setup", "after the tripwire"],
)
async def test_the_line_is_only_for_who_is_fully_signed_in(
    meanwhile: str, status: int, code: str, app: FastAPI, address: str, sql: Sql
) -> None:
    browser = await come_in(app)
    await sql(meanwhile)
    assert await refusal(address, browser) == (status, {"code": code})


@pytest.mark.parametrize(
    "origin",
    [None, "null", f"{OURS}:8080", OURS.replace("http:", "https:"), f"{OURS}.example.com", f"{OURS}/"],
)
async def test_the_line_opens_only_for_our_own_page(
    origin: str | None, app: FastAPI, address: str, commands: list[str]
) -> None:
    """For the cookie, every program on localhost is the same website. So the port counts too."""
    browser = await come_in(app)
    commands.clear()
    assert await refusal(address, browser, origin) == (403, {"code": "wrong_origin"})
    assert commands == [], "it is not even a question for the database"


async def test_the_port_of_our_page_belongs_to_it(redis: Redis) -> None:
    async with another_server(redis, public_origin="http://localhost:5173") as (app, address):
        browser = await come_in(app)
        for other in ("http://localhost", "http://localhost:5174", "http://127.0.0.1:5173"):
            assert await refusal(address, browser, other) == (403, {"code": "wrong_origin"})
        async with open_page(address, browser, "http://localhost:5173") as page:
            assert await still_hears(page, app)


def test_there_is_only_one_way_to_open_a_line(app: FastAPI) -> None:
    """The list of who may use which route (test_sessions) does not show live lines."""
    routes = [
        one for one in iter_route_contexts(app.routes) if isinstance(one.original_route, WebSocketRoute)
    ]
    assert [route.path for route in routes] == ["/api/v1/ws"]


async def test_there_are_at_most_20_lines(
    app: FastAPI, address: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert live.MOST_LINES == 20
    monkeypatch.setattr(live, "MOST_LINES", 2)
    browser = await come_in(app)
    async with open_page(address, browser, OURS):
        async with open_page(address, browser, OURS):
            assert await refusal(address, browser) == (503, {"code": "busy"})

        async def there_is_room() -> bool:
            return len(app.state.hub.lines) < 2

        await until(there_is_room)
        async with open_page(address, browser, OURS) as page:
            assert await still_hears(page, app)


# What it says


async def test_a_page_hears_of_an_alert_at_once(app: FastAPI, address: str) -> None:
    browser = await come_in(app)
    async with open_page(address, browser, OURS) as page, open_page(address, browser, OURS) as other:
        assert await sign_in(Browser(app), "123456", password="wrong") == NO
        assert await page.hears() == await other.hears() == ALERT


async def test_what_is_no_alert_makes_no_noise(app: FastAPI, address: str) -> None:
    async with open_page(address, await come_in(app), OURS) as page:
        await happens(app, Kind.SIGNED_OUT)
        await happens(app, Kind.TEST_ALERT)
        assert await page.hears() == ALERT | {"kind": "test_alert", "seq": 2}


async def test_the_tripwire_locks_every_page_and_signs_it_out(
    app: FastAPI, address: str, phone: Phone
) -> None:
    one, two = await come_in(app), await come_in(app)
    async with open_page(address, one, OURS) as first, open_page(address, two, OURS) as second:
        for _ in range(3):
            assert await sign_in(Browser(app), phone.wrong_code()) == NO
        for page in (first, second):
            heard, closed = await page.hears_until_the_end()
            assert [message.get("kind") for message in heard[:-2]][-1] == "tripwire_fired"
            assert heard[-2:] == [LOCK, SIGNED_OUT]
            assert closed == SESSION_ENDED


@pytest.mark.usefixtures("only_with_a_reason")
async def test_signing_out_closes_all_tabs_of_this_session_and_no_other(app: FastAPI, address: str) -> None:
    browser, other = await come_in(app), await come_in(app)
    async with (
        open_page(address, browser, OURS) as tab,
        open_page(address, browser, OURS) as another_tab,
        open_page(address, other, OURS) as elsewhere,
    ):
        await the_looks_are_over()
        assert (await browser.copy().post("/auth/logout")).status_code == 204
        for page in (tab, another_tab):
            assert await page.hears_until_the_end() == ([SIGNED_OUT], SESSION_ENDED)
        assert await still_hears(elsewhere, app)


# A session can end without any news


@pytest.mark.usefixtures("often")
@pytest.mark.parametrize(
    "end",
    ["revoked_at = now()", "expires_at = now()", "last_active_at = now() - interval '30 minutes'"],
    ids=["the message got lost", "12 hours", "30 minutes without a click"],
)
async def test_whatever_ends_a_session_closes_its_line(
    end: str, app: FastAPI, address: str, sql: Sql
) -> None:
    first, second = await come_in(app), await come_in(app)
    async with open_page(address, first, OURS) as page, open_page(address, second, OURS) as other:
        await the_looks_are_over()
        # Nobody announces this. And the line was open all the time, which is no click
        await sql(f"UPDATE session SET {end} WHERE created_at = (SELECT min(created_at) FROM session)")
        assert await page.hears_until_the_end() == ([SIGNED_OUT], SESSION_ENDED)
        assert await still_hears(other, app)


async def test_it_looks_every_30_seconds() -> None:
    assert live.CHECK_SECONDS == 30


async def test_a_session_that_ends_while_its_line_opens_gets_none(
    app: FastAPI, address: str, sql: Sql
) -> None:
    @app.websocket("/api/v1/too-late")
    async def too_late(websocket: WebSocket) -> None:
        # The cookie was still good a moment ago
        ((session_id,),) = await sql("UPDATE session SET revoked_at = now() RETURNING id")
        await app.state.hub.serve(websocket, session_id)

    async with open_page(address, await come_in(app), OURS, "/too-late") as page:
        assert await page.hears_until_the_end() == ([SIGNED_OUT], SESSION_ENDED)


async def test_an_open_line_is_no_click(app: FastAPI, address: str, sql: Sql) -> None:
    browser = await come_in(app)
    await sql("UPDATE session SET last_active_at = now() - interval '29 minutes'")
    before = await sql("SELECT last_active_at FROM session")
    # Nor is it one when it connects again
    for _ in range(2):
        async with open_page(address, browser, OURS) as page:
            assert await still_hears(page, app)
    assert await sql("SELECT last_active_at FROM session") == before


# Something goes wrong


async def test_who_says_something_is_cut_off(app: FastAPI, address: str) -> None:
    browser = await come_in(app)
    async with open_page(address, browser, OURS) as page, open_page(address, browser, OURS) as other:
        await page.says("hello")
        assert await page.hears_until_the_end() == ([], (1008, ""))
        assert await still_hears(other, app)


@pytest.mark.parametrize("stuck_at", ["websocket.send", "websocket.close"])
async def test_a_page_that_does_not_read_holds_nobody_up(
    stuck_at: str, app: FastAPI, address: str, sql: Sql, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(live, "TAKE_SECONDS", 0.2)
    browser, other = await come_in(app), await come_in(app)
    coming = asyncio.Queue[Message]()
    coming.put_nowait({"type": "websocket.connect"})

    async def send(message: Message) -> None:
        # So the web server does it when its buffer for this page is full
        if message["type"] == stuck_at:
            await asyncio.Event().wait()

    line = {
        "type": "websocket",
        "path": "/api/v1/ws",
        "headers": [(b"origin", OURS.encode()), (b"cookie", browser.cookie_header().encode())],
        "query_string": b"",
        "subprotocols": [],
    }
    stuck = asyncio.create_task(app(line, coming.get, send))
    async with open_page(address, other, OURS) as page:
        for seq in range(1, 4):
            await happens(app, Kind.TEST_ALERT)
            assert (await page.hears())["seq"] == seq
        await browser.copy().post("/auth/logout")
        # Now the web server breaks the connection off
        async with asyncio.timeout(5):
            await stuck
        assert await still_hears(page, app)


@pytest.mark.usefixtures("often")
@pytest.mark.parametrize("trouble", ["gone", "silent"])
async def test_when_the_database_does_not_answer_every_line_closes(
    trouble: str, redis: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Otherwise a line could stay open although its session has ended."""
    monkeypatch.setattr(live, "ANSWER_SECONDS", 0.3)
    async with Door("postgres", 5432) as door:
        url = database.address("db_app_url", host="127.0.0.1", port=door.port)
        async with another_server(redis, db_app_url=url) as (app, address):
            browser = await come_in(app)
            async with open_page(address, browser, OURS) as page:
                if trouble == "gone":
                    await door.shut()
                else:
                    door.jam()
                heard, (number, _) = await page.hears_until_the_end()
                assert (heard, number) == ([], 1013)
            await door.open()
            async with open_page(address, browser, OURS) as page:
                assert await still_hears(page, app)


async def test_when_redis_comes_back_the_page_hears_again(
    redis: Redis, sql: Sql, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(loops, "PAUSE_SECONDS", 0.05)
    async with Door("redis", 6379) as door:
        url = redis_server.address(host="127.0.0.1", port=door.port)
        async with another_server(redis, redis_url=url) as (app, address):
            async with open_page(address, await come_in(app), OURS) as page:
                await door.shut()
                await redis_server.until_listeners(redis, 1)
                # This one can be lost
                await happens(app, Kind.TEST_ALERT)
                await door.open()
                await redis_server.until_listeners(redis, 2)
                await happens(app, Kind.JOB_FAILED)
                while (await page.hears())["kind"] != Kind.JOB_FAILED:
                    pass


def read_log(capsys: pytest.CaptureFixture[str], event: str) -> list[dict[str, Any]]:
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert "holiday" not in json.dumps(lines)
    return [line for line in lines if line["event"] == event]


async def test_the_log_says_who_came_and_why_it_ended(
    app: FastAPI, address: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """One line for each, when it has closed. Never its address: that can hold anything."""
    browser = await come_in(app)
    configure_logging(SETTINGS)
    await refusal(address, browser, "null", "/ws?name=holiday.jpg")
    async with open_page(address, browser, OURS):
        pass
    async with open_page(address, browser, OURS) as page:
        await page.says("holiday.jpg")
        await page.hears_until_the_end()
    found: list[tuple[object, ...]] = []

    async def are_there() -> bool:
        for line in read_log(capsys, "request"):
            if line["method"] == "WS":
                found.append((line["route"], line["status"]))
        return len(found) == 3

    await until(are_there)
    assert found == [("/api/v1/ws", 403), ("/api/v1/ws", 101), ("/api/v1/ws", 1008)]


async def test_a_bug_in_the_look_at_the_sessions_closes_every_line_with_its_code(
    app: FastAPI, address: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def breaks(*_: object) -> None:
        raise ValueError("holiday.jpg")

    async with open_page(address, await come_in(app), OURS) as page:
        monkeypatch.setattr(live, "open_sessions", breaks)
        await happens(app, Kind.SIGNED_OUT)
        heard, (number, code) = await page.hears_until_the_end()
    assert (heard, number) == ([], 1011)
    (bug,) = read_log(capsys, "live_failed")
    assert bug["ref"] == code and code.startswith("E-")


@pytest.mark.parametrize("when", ["before it opens", "after"])
async def test_a_bug_in_one_line_gets_a_code_too(
    when: str, app: FastAPI, address: str, capsys: pytest.CaptureFixture[str]
) -> None:
    @app.websocket("/api/v1/broken")
    async def broken(websocket: WebSocket) -> None:
        if when == "after":
            await websocket.accept()
        raise ValueError("holiday.jpg")

    configure_logging(SETTINGS)
    if when == "after":
        async with open_page(address, Browser(app), OURS, "/broken") as page:
            _, (number, code) = await page.hears_until_the_end()
        assert number == 1011
    else:
        status, body = await refusal(address, Browser(app), path="/broken")
        assert (status, body["code"]) == (500, "internal_error")
        code = body["ref"]
    (bug,) = read_log(capsys, "request_failed")
    assert bug["ref"] == code and code.startswith("E-")
