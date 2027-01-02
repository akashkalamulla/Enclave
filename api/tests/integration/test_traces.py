"""What a try leaves behind: how it is counted, and what the log gets (D39)."""

import asyncio
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo, available_timezones

import pytest
from audit_log import whole_log
from fastapi import FastAPI
from helpers import Sql
from signing_in import no_place_left
from sqlalchemy import DateTime, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from enclave.auth.sessions import AuthMethod
from enclave.auth.sign_in import Mistake
from enclave.auth.traces import (
    QUARTER,
    LoginAttempt,
    count_attempt,
    leave_trace,
    quarter_of,
    write_joint_entry,
)
from enclave.db import CONNECTIONS
from enclave.events import Kind

COLOMBO = ZoneInfo("Asia/Colombo")
HERE, THERE = "203.0.113.7", "203.0.113.8"
WRONG_PASSWORD = {"method": "password_totp", "reason": "wrong_password"}


# One row for each quarter of an hour


async def count(server: AsyncSession, **other: Any) -> None:
    """Count this try. Inside one test all of them have the same time, because it is one transaction."""
    one: dict[str, Any] = {
        "ip": "203.0.113.7",
        "method": AuthMethod.APP_CODE,
        "result": "refused",
        "reason": Mistake.WRONG_CODE,
    }
    await count_attempt(server, **{**one, **other})


async def tries(server: AsyncSession) -> list[int]:
    return sorted(await server.scalars(select(LoginAttempt.tries)))


async def test_the_same_try_again_makes_no_new_row(server: AsyncSession) -> None:
    await count(server)
    await count(server)
    found = (await server.scalars(select(LoginAttempt))).one()
    assert (found.ip, found.method, found.result) == ("203.0.113.7", "password_totp", "refused")
    assert (found.reason, found.tries) == ("wrong_code", 2)


@pytest.mark.parametrize(
    "other",
    [
        {"ip": "203.0.113.8"},
        {"ip": None},
        {"method": AuthMethod.RECOVERY_CODE},
        {"result": "blocked"},
        {"reason": Mistake.WRONG_PASSWORD},
        {"reason": None},
    ],
)
async def test_another_address_or_another_reason_is_a_row_of_its_own(
    other: dict[str, str | None], server: AsyncSession
) -> None:
    await count(server)
    await count(server, **other)
    assert await tries(server) == [1, 1]


async def test_all_addresses_without_a_place_share_one_row(server: AsyncSession) -> None:
    """For PostgreSQL, two empty fields are normally never the same. Here they must be."""
    for _ in range(3):
        await count(server, ip=None, result="signed_in", reason=None)
    assert await tries(server) == [3]


async def test_the_next_quarter_of_an_hour_is_a_row_of_its_own(server: AsyncSession, sql: Sql) -> None:
    await count(server)
    await server.commit()
    await sql("UPDATE login_attempt SET starts_at = starts_at - interval '15 minutes'")
    await count(server)
    assert await tries(server) == [1, 1]


async def test_ten_to_midnight_and_ten_past_it_are_two_days(server: AsyncSession) -> None:
    """Colombo is 5 hours 30 minutes ahead of world time. A full hour there would go over midnight."""
    late = datetime(2027, 1, 5, 23, 50, tzinfo=COLOMBO)
    for moment, start in {
        late: datetime(2027, 1, 5, 23, 45, tzinfo=COLOMBO),
        late + timedelta(minutes=20): datetime(2027, 1, 6, tzinfo=COLOMBO),
    }.items():
        assert await server.scalar(select(quarter_of(literal(moment, DateTime(timezone=True))))) == start


def test_every_midnight_is_a_border_wherever_the_owner_lives() -> None:
    for name in available_timezones():
        first = datetime(2027, 1, 1, tzinfo=ZoneInfo(name))
        for day in range(366):
            midnight = first + timedelta(days=day)
            assert midnight.timestamp() % QUARTER.total_seconds() == 0, midnight


# What the log gets. The rule itself is in `test_limits.py`


async def leaves(app: FastAPI, kind: Kind = Kind.SIGN_IN_REFUSED, ip: str = HERE, **other: Any) -> None:
    """Somebody who is not signed in has done this, in a request of its own. Normally a wrong password."""
    more: dict[str, Any] = {"method": AuthMethod.APP_CODE, "reason": Mistake.WRONG_PASSWORD} | other
    async with app.state.sessions.begin() as session:
        await leave_trace(session, ip, kind, **more)


async def is_blocked(app: FastAPI, ip: str = HERE) -> None:
    await leaves(app, Kind.ADDRESS_BLOCKED, ip, reason=None)


async def an_hour_goes_by(sql: Sql, minutes: int = 60) -> None:
    """Since the last joint entry."""
    await sql("UPDATE joint_entry SET told_at = told_at - make_interval(mins => :minutes)", minutes=minutes)


async def counted_for(sql: Sql) -> dict[str | None, int]:
    """All tries of each address. None: of all that have no place."""
    return dict(await sql("SELECT ip, sum(tries) FROM login_attempt GROUP BY ip"))


@pytest.mark.usefixtures("tables")
async def test_a_try_leaves_its_entry_and_its_number(app: FastAPI, sql: Sql) -> None:
    await leaves(app, Kind.ADDRESS_LOCKED, locked_minutes=15, closed_minutes=None)
    (entry,) = await whole_log(sql)
    assert (entry.kind, entry.actor, entry.ip) == ("address_locked", "unknown", HERE)
    assert entry.details == WRONG_PASSWORD | {"locked_minutes": 15}
    assert await sql("SELECT ip, method, result, reason, tries FROM login_attempt") == [
        (HERE, "password_totp", "refused", "wrong_password", 1)
    ]


@pytest.mark.usefixtures("tables")
async def test_a_hundred_requests_from_a_blocked_address_are_one_entry(app: FastAPI, sql: Sql) -> None:
    for _ in range(100):
        await is_blocked(app)
    (entry,) = await whole_log(sql)
    assert (entry.kind, entry.ip, entry.details) == ("address_blocked", HERE, {"method": "password_totp"})
    assert await counted_for(sql) == {HERE: 100}
    assert await sql("SELECT DISTINCT result, reason FROM login_attempt") == [("blocked", None)]


@pytest.mark.usefixtures("tables")
async def test_two_hundred_addresses_at_once_are_twenty_entries_and_a_joint_one(
    app: FastAPI, sql: Sql
) -> None:
    free_connection = asyncio.Semaphore(CONNECTIONS)

    async def one(ip: str, **other: Any) -> None:
        async with free_connection:
            await leaves(app, ip=ip, **other)

    strangers = [one(f"198.51.100.{number}") for number in range(200)]
    strangers.insert(100, one(HERE, reason=Mistake.WRONG_CODE, always=True))
    await asyncio.gather(*strangers)
    log = await whole_log(sql)
    own = [entry for entry in log if entry.kind == "sign_in_refused"]
    # The one with the right password is among them
    assert len(own) == len({entry.ip for entry in own}) == 21 and HERE in {entry.ip for entry in own}
    (joint,) = [entry for entry in log if entry not in own]
    assert (joint.kind, joint.actor, joint.ip) == ("many_addresses", "unknown", None)
    assert joint.details == {"addresses": 1, "tries": 1}
    assert await counted_for(sql) == {entry.ip: 1 for entry in own} | {None: 180}

    await an_hour_goes_by(sql)
    await leaves(app, ip=THERE)
    *before, rest = await whole_log(sql)
    assert before == log
    assert rest.details == {"addresses": 180, "tries": 180}
    assert len(own) + joint.details["tries"] + rest.details["tries"] == 200 + 1 + 1


@pytest.mark.usefixtures("tables")
async def test_a_place_is_free_again_when_its_address_was_quiet_for_a_day(app: FastAPI, sql: Sql) -> None:
    await no_place_left(sql)
    await leaves(app)
    await sql(
        "UPDATE logged_ip SET own_entry_at = own_entry_at - interval '24 hours'"
        " WHERE ip = (SELECT min(ip) FROM logged_ip WHERE own_entry_at IS NOT NULL)"
    )
    await leaves(app)
    await leaves(app, ip=THERE)
    assert [(entry.kind, entry.ip) for entry in await whole_log(sql)] == [
        ("many_addresses", None),
        ("sign_in_refused", HERE),
    ]


@pytest.mark.usefixtures("tables")
async def test_the_work_is_the_same_whatever_the_log_gets(
    app: FastAPI, sql: Sql, commands: list[str]
) -> None:
    """With the right password a try has an entry, when others have none. Nobody may notice that."""
    work = []
    got: list[int] = []
    for request in (
        leaves(app),
        is_blocked(app),
        is_blocked(app),  # Nothing
        no_place_left(sql),
        leaves(app, ip=THERE),  # The joint one
        leaves(app, ip=THERE),  # Nothing
        leaves(app, ip=THERE, reason=Mistake.WRONG_CODE, always=True),
        leaves(app, Kind.TRIPWIRE_FIRED, THERE, always=True, locked_minutes=15, closed_minutes=1380),
    ):
        commands.clear()
        await request
        if commands:
            work.append(list(commands))
            got.append(len(await whole_log(sql)))
    assert got == [1, 2, 2, 3, 3, 4, 5]
    assert len(work[0]) >= 9 and all(one == work[0] for one in work)


# The rest, when no further try comes


async def both_look(app: FastAPI) -> None:
    """Two workers at the same moment. It may happen for a while after an update."""
    await asyncio.gather(write_joint_entry(app.state.sessions), write_joint_entry(app.state.sessions))


@pytest.mark.usefixtures("tables")
async def test_an_hour_later_the_worker_tells_the_rest_once(app: FastAPI, sql: Sql) -> None:
    await both_look(app)
    await no_place_left(sql)
    await leaves(app)
    await an_hour_goes_by(sql)
    # There is nothing that the first one has not told
    await both_look(app)
    assert len(await whole_log(sql)) == 1

    await an_hour_goes_by(sql, minutes=-60)
    for ip in (HERE, HERE, THERE):
        await leaves(app, ip=ip)
    await an_hour_goes_by(sql, minutes=59)
    await both_look(app)
    assert len(await whole_log(sql)) == 1
    await an_hour_goes_by(sql, minutes=1)
    for _ in range(2):
        await both_look(app)
    _, rest = await whole_log(sql)
    assert (rest.kind, rest.actor, rest.ip) == ("many_addresses", "unknown", None)
    assert rest.details == {"addresses": 2, "tries": 3}
