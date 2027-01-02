"""What a stranger can fill has an end (D39). The server's role may not delete a row anywhere. Only this
function in the database can, and it takes nothing but what is old enough."""

import asyncio
from datetime import timedelta

import pytest
from helpers import Sql
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from enclave.auth.sessions import OwnerSession

MINUTE = timedelta(minutes=1)

# How to add a row that is so old, and after how many days it goes
TABLES = {
    "login_attempt": (
        "INSERT INTO login_attempt (starts_at, method, result)"
        " VALUES (now() - CAST(:age AS interval), 'password_totp', 'signed_in')",
        90,
    ),
    "session": (
        "INSERT INTO session (token_hash, auth_method, expires_at)"
        " VALUES (sha256(random()::text::bytea), 'password_totp', now() - CAST(:age AS interval))",
        90,
    ),
    "ip_lockout": (
        "INSERT INTO ip_lockout (ip, last_try_at) VALUES (random()::text, now() - CAST(:age AS interval))",
        2,
    ),
    "logged_ip": (
        "INSERT INTO logged_ip (ip, seen_at) VALUES (random()::text, now() - CAST(:age AS interval))",
        2,
    ),
}


async def delete_old_rows(server: AsyncSession) -> int:
    """With the role of the server. The answer: how many rows are gone."""
    async with asyncio.timeout(5):
        gone: int = await server.scalar(text("SELECT delete_old_rows()"))
    return gone


@pytest.mark.parametrize("table", TABLES)
async def test_a_row_goes_when_it_is_old_enough_and_not_a_minute_before(
    table: str, server: AsyncSession, sql: Sql
) -> None:
    add, days = TABLES[table]
    await sql(add, age=timedelta(days=days) - MINUTE)
    young = await sql(f"SELECT * FROM {table}")
    await sql(add, age=timedelta(days=days) + MINUTE)

    assert await delete_old_rows(server) == 1
    assert list(await server.execute(text(f"SELECT * FROM {table}"))) == young


async def test_an_address_that_has_nothing_to_forget_goes_too(server: AsyncSession, sql: Sql) -> None:
    """A complete sign-in empties its row. The server can't delete it."""
    await sql("INSERT INTO ip_lockout (ip) VALUES ('203.0.113.7')")
    assert await delete_old_rows(server) == 1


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

    assert await delete_old_rows(server) == 0
    assert await server.scalar(select(func.count()).select_from(OwnerSession)) == 1


async def test_a_row_that_somebody_needs_right_now_stays_until_the_next_night(
    server: AsyncSession, sql: Sql, migrator: AsyncEngine
) -> None:
    add, days = TABLES["ip_lockout"]
    await sql(add, age=timedelta(days=days + 1))
    async with migrator.begin() as somebody:
        await somebody.execute(text("SELECT 1 FROM ip_lockout FOR UPDATE"))
        # It does not wait either
        assert await delete_old_rows(server) == 0
    assert await delete_old_rows(server) == 1


async def test_very_many_old_rows_go_in_several_steps(server: AsyncSession, sql: Sql) -> None:
    """One step with millions of rows would take longer than a command may."""
    await sql(
        "INSERT INTO logged_ip (ip, seen_at)"
        " SELECT number, now() - interval '3 days' FROM generate_series(1, 10001) AS number"
    )
    assert [await delete_old_rows(server) for _ in range(3)] == [10_000, 1, 0]


async def test_the_log_stays_for_ever(server: AsyncSession, sql: Sql) -> None:
    await sql(
        "INSERT INTO audit_event (seq, format, at, kind, actor, result, details, prev_hash, hash)"
        " VALUES (1, 1, now() - interval '10 years', 'signed_in', 'owner', 'allowed', '{}', :hash, :hash)",
        hash=b"h" * 32,
    )
    assert await delete_old_rows(server) == 0
    assert await sql("SELECT seq FROM audit_event") == [(1,)]
