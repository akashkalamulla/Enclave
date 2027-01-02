"""The page Activity: reading the audit log, and the check that finds what somebody changed."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import timedelta
from typing import Any
from urllib.parse import urlencode

import pytest
from audit_log import fill, whole_log
from browser import Browser
from database import guard
from fakes.phone import Phone
from fastapi import FastAPI
from helpers import Sql
from signing_in import DONE, sign_in
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from enclave.audit import Checked, check_log
from enclave.chain import Entry, hash_of
from enclave.events import Actor, Kind, record_event


@pytest.fixture
async def browser(app: FastAPI, phone: Phone, sql: Sql) -> Browser:
    """Signed in, and the log is empty again."""
    browser = Browser(app)
    assert await sign_in(browser, phone.code()) == DONE
    return browser


@pytest.fixture
async def log(browser: Browser, migrator: AsyncEngine) -> list[Entry]:
    """Nine good entries. The guard is off, so a test can play the one who has the whole database."""
    async with migrator.begin() as connection:
        await guard(connection, on=False)
    await _forget(migrator)
    return await fill(migrator, 9)


async def _forget(migrator: AsyncEngine) -> None:
    async with migrator.begin() as connection:
        # Otherwise the alerts of the old entries belong to the new ones, because they have the same numbers
        for table in ("alert_delivery", "alert", "audit_event"):
            await connection.exec_driver_sql(f"DELETE FROM {table}")
        await connection.exec_driver_sql(
            "UPDATE audit_head SET seq = 0, hash = decode(repeat('00', 32), 'hex')"
        )


async def verify(browser: Browser) -> dict[str, Any]:
    answer = await browser.post("/audit/verify")
    assert answer.status_code == 200
    body: dict[str, Any] = answer.json()
    return body


# The check


async def test_a_good_log_is_fine(browser: Browser, sql: Sql) -> None:
    # The sign-in of the fixture
    assert await verify(browser) == {"ok": True, "checked": 1, "first_break_seq": None}
    await whole_log(sql)


async def test_an_empty_log_is_fine(app: FastAPI, tables: None) -> None:
    assert await check_log(app.state.sessions) == Checked(0, None)


@pytest.mark.parametrize(
    ("harm", "first_break"),
    [
        ("UPDATE audit_event SET result = 'blocked' WHERE seq = 2", 2),
        ("UPDATE audit_event SET at = at + interval '1 microsecond' WHERE seq = 1", 1),
        ("UPDATE audit_event SET ip = '203.0.113.7' WHERE seq = 9", 9),
        ("UPDATE audit_event SET details = '[]' WHERE seq = 5", 5),
        # An unknown way to calculate. Nobody can say that this entry is good
        ("UPDATE audit_event SET format = 2 WHERE seq = 5", 5),
        ("DELETE FROM audit_event WHERE seq = 1", 1),
        ("DELETE FROM audit_event WHERE seq = 5", 5),
        ("DELETE FROM audit_event WHERE seq = 9", 9),
        ("DELETE FROM audit_event WHERE seq > 6", 7),
        ("DELETE FROM audit_event", 1),
        ("DELETE FROM audit_head", 1),
        ("UPDATE audit_head SET seq = 7, hash = (SELECT hash FROM audit_event WHERE seq = 7)", 8),
        ("UPDATE audit_head SET seq = 0, hash = decode(repeat('00', 32), 'hex')", 1),
        ("UPDATE audit_head SET hash = decode(repeat('00', 32), 'hex')", 9),
        ("UPDATE audit_head SET seq = 12", 10),
    ],
)
async def test_the_check_names_the_first_number_that_does_not_fit(
    harm: str, first_break: int, log: list[Entry], browser: Browser, sql: Sql
) -> None:
    assert await verify(browser) == {"ok": True, "checked": 9, "first_break_seq": None}
    await sql(harm)
    assert await verify(browser) == {
        "ok": False,
        "checked": first_break - 1,
        "first_break_seq": first_break,
    }


@pytest.mark.parametrize(("changed", "first_break"), [(5, 6), (9, 9)])
async def test_a_changed_entry_with_a_new_hash_is_noticed_one_later(
    changed: int, first_break: int, log: list[Entry], browser: Browser, sql: Sql
) -> None:
    # A word that no entry has, so it is always a change
    new_hash = hash_of(replace(log[changed - 1], result="nonsense"))
    await sql(
        "UPDATE audit_event SET result = 'nonsense', hash = :new_hash WHERE seq = :changed",
        new_hash=new_hash,
        changed=changed,
    )
    assert (await verify(browser))["first_break_seq"] == first_break


async def test_an_empty_log_with_another_start_is_broken(app: FastAPI, sql: Sql) -> None:
    await sql("UPDATE audit_head SET hash = decode(repeat('11', 32), 'hex')")
    assert await check_log(app.state.sessions) == Checked(0, 1)


@pytest.mark.parametrize("number", [1000, 1001, 2000, 2500])
async def test_a_long_log_is_checked_in_parts_and_no_border_hides_a_break(
    number: int, app: FastAPI, migrator: AsyncEngine, log: list[Entry], sql: Sql, commands: list[str]
) -> None:
    await _forget(migrator)
    await fill(migrator, 2500)
    assert await check_log(app.state.sessions) == Checked(2500, None)
    # The newest number, and then three parts
    assert len(commands) == 4
    for harm in (
        "UPDATE audit_event SET kind = 'x' WHERE seq = :n",
        "DELETE FROM audit_event WHERE seq = :n",
    ):
        await sql(harm, n=number)
        assert await check_log(app.state.sessions) == Checked(number - 1, number)


async def test_an_entry_that_arrives_during_the_check_is_no_break(
    app: FastAPI, migrator: AsyncEngine, log: list[Entry], sql: Sql
) -> None:
    real = app.state.sessions

    @asynccontextmanager
    async def busy() -> AsyncIterator[AsyncSession]:
        async with real() as session:
            yield session
        async with real.begin() as session:
            await record_event(session, Kind.SIGNED_OUT, Actor.OWNER, None)

    assert await check_log(busy) == Checked(9, None)  # type: ignore[arg-type]
    assert len(await whole_log(sql)) > 9


# The pages


async def page(browser: Browser, **wanted: object) -> dict[str, Any]:
    answer = await browser.get(f"/audit?{urlencode(wanted)}")
    assert answer.status_code == 200 and "prev_hash" not in answer.text
    body: dict[str, Any] = answer.json()
    return body


def numbers(body: dict[str, Any]) -> list[int]:
    return [entry["seq"] for entry in body["entries"]]


async def test_an_entry_has_everything_for_the_page(log: list[Entry], browser: Browser) -> None:
    body = await page(browser)
    assert numbers(body) == [9, 8, 7, 6, 5, 4, 3, 2, 1]
    assert (body["total"], body["next_before"]) == (9, None)
    assert body["entries"][-1] == {
        "seq": 1,
        "at": "2027-01-01T00:00:00Z",
        "kind": "setup_started",
        "actor": "owner",
        "result": "ok",
        "device": None,
        "ip": None,
        "country": None,
        "details": {"number": 0},
        "hash": log[0].hash.hex(),
        "alert": None,
    }


async def test_page_after_page_shows_every_number_once(
    log: list[Entry], browser: Browser, app: FastAPI
) -> None:
    seen, before = [], None
    while True:
        body = await page(browser, limit=4, **({"before": before} if before else {}))
        seen.append(numbers(body))
        before = body["next_before"]
        if before is None:
            break
        # Something happens while the owner reads
        async with app.state.sessions.begin() as session:
            await record_event(session, Kind.SIGNED_OUT, Actor.OWNER, None)
    assert seen == [[9, 8, 7, 6], [5, 4, 3, 2], [1]]
    assert body["total"] == 11


async def test_a_last_page_that_is_just_full_has_no_next_one(log: list[Entry], browser: Browser) -> None:
    body = await page(browser, limit=5, before=6)
    assert (numbers(body), body["next_before"]) == ([5, 4, 3, 2, 1], None)


async def test_the_normal_page_has_fifty(log: list[Entry], browser: Browser, migrator: AsyncEngine) -> None:
    await _forget(migrator)
    await fill(migrator, 120)
    body = await page(browser)
    assert (len(body["entries"]), body["next_before"], body["total"]) == (50, 71, 120)
    assert len((await page(browser, limit=100))["entries"]) == 100


@pytest.mark.parametrize(
    ("group", "kinds"),
    [
        (
            "sign_ins",
            {
                "signed_in",
                "recovery_code_used",
                "sign_in_refused",
                "tripwire_fired",
                "app_codes_closed",
                "address_locked",
                "address_blocked",
                "many_addresses",
                "signed_out",
            },
        ),
        (
            "keys_settings",
            {"setup_started", "authenticator_added", "password_changed", "test_alert", "job_failed"},
        ),
        ("blocked", {"tripwire_fired", "app_codes_closed", "address_locked", "address_blocked"}),
    ],
)
async def test_a_tab_shows_only_its_kinds(
    group: str, kinds: set[str], log: list[Entry], browser: Browser, migrator: AsyncEngine
) -> None:
    await _forget(migrator)
    log = await fill(migrator, len(Kind))
    wanted = [entry.seq for entry in reversed(log) if entry.kind in kinds]
    body = await page(browser, group=group)
    assert numbers(body) == wanted and len(wanted) == len(kinds)
    # The number beside it is always the whole log
    assert body["total"] == len(Kind)
    since = log[3].at
    later = [entry.seq for entry in reversed(log) if entry.kind in kinds and entry.at >= since]
    assert numbers(await page(browser, group=group, since=since.isoformat())) == later
    first = await page(browser, group=group, limit=1)
    assert numbers(first) == wanted[:1] and first["next_before"] == (wanted[0] if wanted[1:] else None)


async def test_since_counts_from_exactly_that_moment_in_every_time_zone(
    log: list[Entry], browser: Browser
) -> None:
    assert numbers(await page(browser, since="2027-01-01T05:35:00+05:30")) == [9, 8, 7, 6]
    later = (log[5].at + timedelta(microseconds=1)).isoformat()
    assert numbers(await page(browser, since=later)) == [9, 8, 7]


async def test_the_search_finds_every_entry_of_an_address(app: FastAPI, browser: Browser) -> None:
    strange, network, phone = "203.0.113.7", "2001:db8:1:2::/64", "fd7a:115c:a1e0::5"
    async with app.state.sessions.begin() as session:
        for kind, ip in (
            (Kind.SIGN_IN_REFUSED, strange),
            (Kind.SIGN_IN_REFUSED, network),
            (Kind.TRIPWIRE_FIRED, strange),
            (Kind.SIGNED_IN, phone),
            (Kind.JOB_FAILED, None),
        ):
            await record_event(session, kind, Actor.UNKNOWN, ip)
    for typed, found in {
        # The sign-in of the fixture
        browser.ip: [1],
        strange: [4, 2],
        # As it stands in the log, and as somebody reads it in another program
        network: [3],
        "2001:DB8:1:2:3:4:5:6": [3],
        phone: [5],
        "198.51.100.1": [],
    }.items():
        assert numbers(await page(browser, ip=typed)) == found, typed
    # Together with a tab and a time
    assert numbers(await page(browser, ip=strange, group="blocked")) == [4]
    assert numbers(await page(browser, ip=strange, since="2100-01-01T00:00:00Z")) == []


@pytest.mark.parametrize(
    ("name", "typed"),
    [
        ("limit", "0"),
        ("limit", "101"),
        ("before", "0"),
        ("before", str(2**63)),
        ("since", "2027-01-01T05:30:00"),
        ("since", "yesterday"),
        # In UTC, these two would be in the year 0 and in the year 10000
        ("since", "0001-01-01T00:00:00+14:00"),
        ("since", "9999-12-31T23:59:59-14:00"),
        ("group", "everything"),
        ("ip", "passport.pdf"),
        ("ip", "203.0.113.7:80"),
        ("ip", "203.0.113.0/24"),
        ("ip", ""),
        ("ip", "1" * 51),
        ("groups", "blocked"),
    ],
)
async def test_a_wrong_question_is_refused(name: str, typed: str, browser: Browser) -> None:
    answer = await browser.get(f"/audit?{urlencode({name: typed})}")
    assert (answer.status_code, answer.json()["code"]) == (422, "validation_failed")
    assert typed not in answer.text or len(typed) < 4


async def test_a_log_that_somebody_changed_can_still_be_read(
    log: list[Entry], browser: Browser, sql: Sql
) -> None:
    await sql(
        "UPDATE audit_event SET kind = 'nonsense', details = '[1]', actor = '', result = '' WHERE seq = 5"
    )
    await sql("DELETE FROM audit_head")
    body = await page(browser)
    assert len(body["entries"]) == 9 and body["entries"][4]["kind"] == "nonsense"
