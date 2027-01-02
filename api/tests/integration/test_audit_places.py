"""Every place that writes into the audit log: exactly one entry, with the right words, or nothing at all."""

import asyncio
from collections import Counter
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any

import httpx2
import pytest
from audit_log import whole_log
from browser import Browser
from database import guard
from fakes.phone import Clock, Phone
from fastapi import FastAPI
from helpers import EMAIL, PASSWORD, Sql
from signing_in import NEW_PASSWORD, NO, at_the_same_moment, is_signed_out, recover, sign_in
from sqlalchemy.ext.asyncio import AsyncEngine

ANNA = {"email": EMAIL, "password": PASSWORD}
NEW = "another test password"
HERE = "203.0.113.7"
NOTHING: Mapping[str, str] = {}


@dataclass
class World:
    """The owner with a phone and recovery codes. Nothing has happened yet."""

    app: FastAPI
    sql: Sql
    phone: Phone
    clock: Clock
    codes: list[str]

    async def before_the_setup(self) -> None:
        await self.sql("DELETE FROM recovery_code")
        await self.sql("DELETE FROM owner")

    def browser(self) -> Browser:
        """The one that sends the request. Everything before it comes from other addresses."""
        return Browser(self.app, HERE)

    async def wrong_codes(self, count: int) -> None:
        for _ in range(count):
            assert await sign_in(Browser(self.app), self.phone.wrong_code()) == NO

    async def everything(self) -> list[Any]:
        tables = ("owner", "session", "recovery_code", "login_attempt", "audit_event")
        return [await self.sql(f"SELECT * FROM {table} ORDER BY 1") for table in tables]


@pytest.fixture
def world(app: FastAPI, sql: Sql, phone: Phone, clock: Clock, recovery_codes: list[str]) -> World:
    return World(app, sql, phone, clock, recovery_codes)


# Each place: first what happens before it, and then the one request that writes the entry

type Request = Callable[[], Awaitable[httpx2.Response]]
type Place = Callable[[World], Awaitable[Request]]


async def _start(world: World) -> Request:
    await world.before_the_setup()
    return lambda: world.browser().post("/setup", ANNA)


async def _start_again(world: World) -> Request:
    start = await _start(world)
    await start()
    return start


async def _first_code(world: World) -> Request:
    await world.before_the_setup()
    browser = world.browser()
    await browser.post("/setup", ANNA)
    phone = Phone((await browser.post("/security/totp")).json()["key"], world.clock)
    return lambda: browser.post("/security/totp/confirm", {"code": phone.code()})


def _with_app(changed: Mapping[str, str] = NOTHING, *, wrong_codes: int = 0) -> Place:
    async def prepare(world: World) -> Request:
        await world.wrong_codes(wrong_codes)
        body = {**ANNA, "code": world.phone.code(), **changed}
        return lambda: world.browser().post("/auth/password", body)

    return prepare


def _with_recovery_code(changed: Mapping[str, str] = NOTHING, *, wrong_codes: int = 0) -> Place:
    async def prepare(world: World) -> Request:
        await world.wrong_codes(wrong_codes)
        body = {**ANNA, "recovery_code": world.codes[0], **changed}
        return lambda: world.browser().post("/auth/recovery-code", body)

    return prepare


def _twice(place: Place) -> Place:
    async def prepare(world: World) -> Request:
        request = await place(world)
        await request()
        return request

    return prepare


def _too_early(place: Place) -> Place:
    async def prepare(world: World) -> Request:
        request = await place(world)
        await world.sql("UPDATE owner SET setup_finished_at = NULL")
        return request

    return prepare


async def _new_password(world: World) -> Request:
    await world.wrong_codes(3)
    browser = world.browser()
    assert await sign_in(browser, world.phone.code()) == NEW_PASSWORD
    return lambda: browser.put("/security/password", {"new_password": NEW})


async def _sign_out(world: World) -> Request:
    browser = Browser(world.app)
    await sign_in(browser, world.phone.code())
    # On the way, for example from the home to a train. The entry says where the click came from
    browser.ip = HERE
    return lambda: browser.post("/auth/logout")


def _refused(method: str, reason: str, kind: str = "sign_in_refused", result: str = "failed") -> Any:
    return 401, (kind, "unknown", result, {"method": method, "reason": reason})


APP, PAPER = "password_totp", "recovery_code"
NO_EMAIL, NO_PASSWORD = {"email": "ben@example.com"}, {"password": "a third test password"}
# They look like one of ours, but they are none
NO_CODE, NO_PAPER = {"code": "000000"}, {"recovery_code": "0000-0000"}
# The name: what happens, the status of the answer, and the entry
PLACES: dict[str, tuple[Place, Any]] = {
    "setup": (_start, (201, ("setup_started", "unknown", "ok", {}))),
    "setup again": (_start_again, (201, ("setup_started", "unknown", "ok", {}))),
    "first code": (_first_code, (200, ("authenticator_added", "owner", "ok", {}))),
    "app": (
        _with_app(),
        (200, ("signed_in", "owner", "allowed", {"method": APP, "only_new_password": False})),
    ),
    "app, alarm": (
        _with_app(wrong_codes=3),
        (200, ("signed_in", "owner", "allowed", {"method": APP, "only_new_password": True})),
    ),
    "paper": (
        _with_recovery_code(),
        (200, ("recovery_code_used", "owner", "allowed", {"codes_left": 9, "only_new_password": False})),
    ),
    "paper, alarm": (
        _with_recovery_code(wrong_codes=3),
        (200, ("recovery_code_used", "owner", "allowed", {"codes_left": 9, "only_new_password": True})),
    ),
    "app, wrong email": (_with_app(NO_EMAIL), _refused(APP, "wrong_email")),
    "app, wrong password": (_with_app(NO_PASSWORD), _refused(APP, "wrong_password")),
    "app, wrong code": (_with_app(NO_CODE), _refused(APP, "wrong_code")),
    "app, used code": (_twice(_with_app()), _refused(APP, "used_code")),
    "app, too early": (_too_early(_with_app()), _refused(APP, "setup_not_finished")),
    "paper, wrong email": (_with_recovery_code(NO_EMAIL), _refused(PAPER, "wrong_email")),
    "paper, wrong password": (_with_recovery_code(NO_PASSWORD), _refused(PAPER, "wrong_password")),
    "paper, wrong code": (_with_recovery_code(NO_PAPER), _refused(PAPER, "wrong_code")),
    "paper, used code": (_twice(_with_recovery_code()), _refused(PAPER, "used_code")),
    "paper, too early": (_too_early(_with_recovery_code()), _refused(PAPER, "setup_not_finished")),
    "app, third wrong code": (
        _with_app(NO_CODE, wrong_codes=2),
        _refused(APP, "wrong_code", "tripwire_fired", "blocked"),
    ),
    "paper, third wrong code": (
        _with_recovery_code(NO_PAPER, wrong_codes=2),
        _refused(PAPER, "wrong_code", "tripwire_fired", "blocked"),
    ),
    "app, fourth wrong code": (_with_app(NO_CODE, wrong_codes=3), _refused(APP, "wrong_code")),
    "new password": (_new_password, (200, ("password_changed", "owner", "ok", {}))),
    "sign out": (_sign_out, (204, ("signed_out", "owner", "ok", {}))),
}


@pytest.fixture
def not_all_zeros(phone: Phone, clock: Clock) -> None:
    """The one time in a few hundred thousand when 000000 is the right code."""
    while phone.wrong_code() != "000000":
        clock.forward(30)


@pytest.mark.usefixtures("not_all_zeros")
@pytest.mark.parametrize("place", PLACES)
async def test_each_place_writes_exactly_one_entry(place: str, world: World) -> None:
    prepare, (status, words) = PLACES[place]
    request = await prepare(world)
    before = await whole_log(world.sql)
    assert (await request()).status_code == status
    log = await whole_log(world.sql)
    assert log[:-1] == before
    assert (log[-1].kind, log[-1].actor, log[-1].result, log[-1].details) == words
    assert log[-1].ip == HERE


@pytest.mark.usefixtures("not_all_zeros")
@pytest.mark.parametrize("place", PLACES)
async def test_when_the_entry_can_not_be_written_nothing_happens(
    place: str, world: World, migrator: AsyncEngine
) -> None:
    request = await PLACES[place][0](world)
    before = await world.everything()
    async with migrator.begin() as connection:
        await guard(connection, on=False)
    await world.sql("DELETE FROM audit_head")
    answer = await request()
    assert (answer.status_code, answer.json()["code"]) == (500, "internal_error")
    assert "set-cookie" not in answer.headers
    assert await world.everything() == before


async def test_a_no_that_changes_nothing_leaves_no_entry(world: World) -> None:
    choosing, old = Browser(world.app), Browser(world.app)
    await sign_in(old, world.phone.code())
    await world.wrong_codes(3)
    await sign_in(choosing, world.phone.next_code())
    without = choosing.copy()
    del without.cookies["__Host-enclave_csrf"]
    before = await whole_log(world.sql)
    for browser, method, path, body, status in (
        (Browser(world.app), "POST", "/setup", ANNA, 409),
        (Browser(world.app), "POST", "/auth/password", ANNA | {"code": "12345"}, 422),
        (Browser(world.app), "POST", "/auth/logout", None, 401),
        (old, "POST", "/auth/logout", None, 401),
        (choosing, "PUT", "/security/password", {"new_password": PASSWORD}, 400),
        (choosing, "PUT", "/security/password", {"new_password": "short"}, 422),
        (choosing, "POST", "/security/totp", None, 403),
        (without, "POST", "/auth/logout", None, 403),
    ):
        assert (await browser.send(method, path, body)).status_code == status
    assert await whole_log(world.sql) == before


async def test_a_wrong_first_code_leaves_no_entry(world: World) -> None:
    await world.before_the_setup()
    browser = Browser(world.app)
    await browser.post("/setup", ANNA)
    phone = Phone((await browser.post("/security/totp")).json()["key"], world.clock)
    answer = await browser.post("/security/totp/confirm", {"code": phone.wrong_code()})
    assert answer.status_code == 400
    assert [entry.kind for entry in await whole_log(world.sql)] == ["setup_started"]


# At the same moment


async def test_signing_out_twice_at_once_is_one_entry(world: World, migrator: AsyncEngine) -> None:
    browser = Browser(world.app)
    await sign_in(browser, world.phone.code())
    answers = await at_the_same_moment(
        migrator,
        browser.copy().post("/auth/logout"),
        browser.copy().post("/auth/logout"),
        wait_for="SELECT 1 FROM session FOR UPDATE",
    )
    # Both are signed out now, and that is what both wanted
    assert [answer.status_code for answer in answers] == [204, 204]
    assert await is_signed_out(browser)
    assert [entry.kind for entry in await whole_log(world.sql)] == ["signed_in", "signed_out"]


async def test_thirty_requests_at_once_make_one_chain(world: World) -> None:
    app, phone = world.app, world.phone
    open_ones = [Browser(app) for _ in range(5)]
    await world.wrong_codes(3)
    for browser in open_ones:
        assert await sign_in(browser, phone.next_code()) == NEW_PASSWORD
    before = await whole_log(world.sql)

    async def status(answer: Awaitable[httpx2.Response]) -> tuple[int, dict[str, Any]]:
        got = await answer
        return got.status_code, got.json() if got.content else {}

    async with asyncio.timeout(30):
        answers = await asyncio.gather(
            *(sign_in(Browser(app), phone.wrong_code()) for _ in range(8)),
            *(sign_in(Browser(app), phone.code(later=30)) for _ in range(6)),
            *(sign_in(Browser(app), phone.code(), password=NEW) for _ in range(4)),
            *(recover(Browser(app), code) for code in world.codes[:6]),
            *(status(one.put("/security/password", {"new_password": NEW})) for one in open_ones[:2]),
            *(status(one.post("/auth/logout")) for one in open_ones[1:]),
        )
    assert len(answers) == 30
    got = Counter(answer[0] for answer in answers)
    assert set(got) <= {200, 204, 401, 503}
    entries = (await whole_log(world.sql))[len(before) :]
    kinds = Counter(entry.kind for entry in entries)
    # A 204 has no entry when somebody else ended that session in the same moment
    assert kinds.pop("signed_out", 0) <= got[204]
    assert kinds.total() == got[200] + answers.count(NO) and kinds.total() >= 10


# What never gets in


async def test_nothing_private_gets_into_the_log(world: World) -> None:
    app, sql, clock = world.app, world.sql, world.clock
    await world.before_the_setup()
    browser = Browser(app)
    await browser.post("/setup", ANNA)
    key = (await browser.post("/security/totp")).json()["key"]
    phone, codes, tokens = Phone(key, clock), [], list(browser.cookies.values())
    codes.append(phone.code())
    papers = (await browser.post("/security/totp/confirm", {"code": codes[-1]})).json()["recovery_codes"]
    tokens += browser.cookies.values()
    for password in (PASSWORD, "a third test password"):
        codes.append(phone.next_code())
        await sign_in(browser, codes[-1], password=password)
    tokens += browser.cookies.values()
    await browser.post("/auth/logout")
    for _ in range(3):
        codes.append(phone.wrong_code())
        await sign_in(Browser(app), codes[-1])
    await recover(browser, papers[0])
    tokens += browser.cookies.values()
    await browser.put("/security/password", {"new_password": NEW})
    tokens += browser.cookies.values()
    assert {entry.kind for entry in await whole_log(sql)} == {words[0] for _, (_, words) in PLACES.values()}

    log = str(await sql("SELECT audit_event::text, to_jsonb(audit_event)::text FROM audit_event"))
    log += str(await sql("SELECT audit_head::text FROM audit_head"))
    long_ones = [EMAIL, "anna", "example.com", PASSWORD, NEW, "a third test password", key, *papers, *tokens]
    for secret in (*long_ones, *(paper.replace("-", "") for paper in papers)):
        assert secret.lower() not in log.lower()
    # Six digits may stand in a hash or in a time by luck
    words = str(await sql("SELECT to_jsonb(audit_event) - '{at,hash,prev_hash}'::text[] FROM audit_event"))
    assert "signed_in" in words and not any(code in words for code in codes)
