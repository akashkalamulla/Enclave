"""What a stranger can fill has an end (D39). The server's role may not delete a row anywhere. Only this
function in the database can, and it takes nothing but what is old enough."""

import asyncio
from datetime import timedelta
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from helpers import Sql
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from enclave.auth.old_rows import delete_old_rows
from enclave.auth.sessions import OwnerSession

MINUTE = timedelta(minutes=1)

# After so many days, a row goes
DAYS = {"login_attempt": 90, "session": 90, "ip_lockout": 2, "logged_ip": 2}

_ROWS = {
    "login_attempt": "(ip, method, result, starts_at) SELECT random()::text, 'password_totp', 'signed_in'",
    "session": "(token_hash, auth_method, expires_at) SELECT sha256(random()::text::bytea), 'password_totp'",
    "ip_lockout": "(ip, last_try_at) SELECT random()::text",
    "logged_ip": "(ip, seen_at) SELECT random()::text",
}


async def add_rows(sql: Sql, table: str, age: timedelta, count: int = 1) -> None:
    await sql(
        f"INSERT INTO {table} {_ROWS[table]}, now() - CAST(:age AS interval)"
        " FROM generate_series(1, CAST(:count AS int))",
        age=age,
        count=count,
    )


async def one_step(server: AsyncSession) -> int:
    """With the role of the server. The answer: how many rows are gone."""
    async with asyncio.timeout(5):
        gone: int = await server.scalar(text("SELECT delete_old_rows()"))
    return gone


@pytest.mark.parametrize("table", DAYS)
async def test_a_row_goes_when_it_is_old_enough_and_not_a_minute_before(
    table: str, server: AsyncSession, sql: Sql
) -> None:
    await add_rows(sql, table, timedelta(days=DAYS[table]) - MINUTE)
    young = await sql(f"SELECT * FROM {table}")
    await add_rows(sql, table, timedelta(days=DAYS[table]) + MINUTE)

    assert await one_step(server) == 1
    assert list(await server.execute(text(f"SELECT * FROM {table}"))) == young


async def test_an_address_that_has_nothing_to_forget_goes_too(server: AsyncSession, sql: Sql) -> None:
    """A complete sign-in empties its row. The server can't delete it."""
    await sql("INSERT INTO ip_lockout (ip) VALUES ('203.0.113.7')")
    assert await one_step(server) == 1


async def test_a_taken_over_server_can_not_delete_the_sessions_of_today(server: AsyncSession) -> None:
    """It may change these two times. So they must not count."""
    server.add(
        OwnerSession(
            token_hash=b"f" * 32, auth_method="password_totp", expires_at=func.now() + timedelta(hours=12)
        )
    )
    await server.flush()
    long_ago = func.now() - timedelta(days=100)
    await server.execute(update(OwnerSession).values(revoked_at=long_ago, last_active_at=long_ago))

    assert await one_step(server) == 0
    assert await server.scalar(select(func.count()).select_from(OwnerSession)) == 1


@pytest.mark.parametrize("table", DAYS)
async def test_a_row_that_somebody_needs_right_now_stays_until_the_next_night(
    table: str, server: AsyncSession, sql: Sql, migrator: AsyncEngine
) -> None:
    await add_rows(sql, table, timedelta(days=DAYS[table] + 1))
    async with migrator.begin() as somebody:
        await somebody.execute(text(f"SELECT 1 FROM {table} FOR UPDATE"))
        # It does not wait either
        assert await one_step(server) == 0
    assert await one_step(server) == 1


@pytest.mark.parametrize("table", DAYS)
async def test_very_many_old_rows_go_in_several_steps(table: str, server: AsyncSession, sql: Sql) -> None:
    """One step with millions of rows would take longer than a command may."""
    await add_rows(sql, table, timedelta(days=DAYS[table] + 1), 10_001)
    assert [await one_step(server) for _ in range(3)] == [10_000, 1, 0]


async def test_the_night_after_a_big_one_is_as_fast_and_keeps_to_the_limit(
    server: AsyncSession, sql: Sql
) -> None:
    """Then PostgreSQL believes that the table is nearly empty, and plans as if it were. It chose the 10,000
    rows once for each row of the table: 19 seconds for 10,001 rows, and all of them were gone."""
    await add_rows(sql, "logged_ip", timedelta(days=3), 25_000)
    await sql("DELETE FROM logged_ip")
    await sql("ANALYZE logged_ip")
    await add_rows(sql, "logged_ip", timedelta(days=3), 10_001)
    assert [await one_step(server) for _ in range(3)] == [10_000, 1, 0]


async def test_the_log_stays_for_ever(server: AsyncSession, sql: Sql) -> None:
    await sql(
        "INSERT INTO audit_event (seq, format, at, kind, actor, result, details, prev_hash, hash)"
        " VALUES (1, 1, now() - interval '10 years', 'signed_in', 'owner', 'allowed', '{}', :hash, :hash)",
        hash=b"h" * 32,
    )
    assert await one_step(server) == 0
    assert await sql("SELECT seq FROM audit_event") == [(1,)]


# The job of the worker takes all steps


async def test_the_job_goes_on_until_nothing_old_is_left(app: FastAPI, sql: Sql) -> None:
    """With one step each night, a flood could fill the table faster than that."""
    await add_rows(sql, "logged_ip", timedelta(days=3), 25_000)
    await add_rows(sql, "session", timedelta(days=91))
    await delete_old_rows(app.state.sessions)
    assert await sql("SELECT (SELECT count(*) FROM logged_ip), (SELECT count(*) FROM session)") == [(0, 0)]


async def test_what_is_gone_stays_gone_when_the_job_breaks_in_the_middle(
    app: FastAPI, sql: Sql, monkeypatch: pytest.MonkeyPatch
) -> None:
    await add_rows(sql, "logged_ip", timedelta(days=3), 10_001)
    sessions = app.state.sessions
    monkeypatch.setattr(sessions, "begin", Mock(side_effect=[sessions.begin(), OSError]))
    with pytest.raises(OSError):
        await delete_old_rows(sessions)
    assert await sql("SELECT count(*) FROM logged_ip") == [(1,)]
