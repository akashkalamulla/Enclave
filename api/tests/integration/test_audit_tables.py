"""What the database itself refuses in the audit log, whatever the code of the server does."""

from collections.abc import AsyncIterator
from dataclasses import asdict, replace
from datetime import UTC, datetime
from typing import Any

import database
import pytest
from alembic import command
from helpers import Sql
from sqlalchemy import insert, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from enclave.chain import START, Entry, next_entry
from enclave.events import AuditEvent

FIRST = next_entry(
    START,
    at=datetime(2027, 1, 1, tzinfo=UTC),
    kind="signed_out",
    actor="owner",
    result="ok",
    details={"b": 2, "a": "é"},
)

# Every way to change or remove an entry. They must be refused also when they would not touch any row
HARMFUL = [
    "UPDATE audit_event SET result = 'blocked'",
    "UPDATE audit_event SET result = 'blocked' WHERE false",
    "DELETE FROM audit_event",
    "TRUNCATE audit_event",
    "TRUNCATE audit_event, audit_head CASCADE",
    "MERGE INTO audit_event AS old USING (SELECT 1) AS new ON true WHEN MATCHED THEN DELETE",
    "INSERT INTO audit_event SELECT * FROM audit_event ON CONFLICT (seq) DO UPDATE SET result = 'blocked'",
    "DELETE FROM audit_head",
    "TRUNCATE audit_head",
]


async def add(engine_or_session: Any, entry: Entry) -> None:
    await engine_or_session.execute(insert(AuditEvent).values(asdict(entry)))


@pytest.fixture
async def one_entry(tables: None, migrator: AsyncEngine) -> AsyncIterator[None]:
    async with migrator.begin() as connection:
        await add(connection, FIRST)
    yield
    await database.empty(migrator)


async def test_an_empty_log_begins_before_the_first_entry(sql: Sql) -> None:
    assert await sql("SELECT seq, hash FROM audit_head") == [START]


async def test_an_entry_comes_back_as_it_was(server: AsyncSession) -> None:
    await add(server, FIRST)
    row = (await server.execute(text("SELECT * FROM audit_event"))).one()
    assert Entry(**row._mapping) == FIRST


@pytest.mark.usefixtures("one_entry")
@pytest.mark.parametrize("harmful", HARMFUL)
async def test_the_server_has_no_right_to_do_harm(harmful: str, server: AsyncSession) -> None:
    with pytest.raises(DBAPIError, match="permission denied"):
        await server.execute(text(harmful))


@pytest.mark.usefixtures("one_entry")
@pytest.mark.parametrize("harmful", HARMFUL)
async def test_the_guard_stops_the_strong_role_too(harmful: str, migrator: AsyncEngine) -> None:
    async with migrator.connect() as connection:
        with pytest.raises(DBAPIError, match="The audit log stays as it is"):
            await connection.execute(text(harmful))


@pytest.mark.parametrize(
    "trick",
    ["ALTER TABLE audit_event DISABLE TRIGGER ALL", "SET session_replication_role = replica"],
)
async def test_the_server_can_not_switch_the_guard_off(trick: str, server: AsyncSession) -> None:
    with pytest.raises(DBAPIError, match=r"must be owner|permission denied"):
        await server.execute(text(trick))


@pytest.mark.parametrize(
    ("change", "rule"),
    [
        ({"seq": 0}, "audit_event_from_one_check"),
        ({"hash": b"h" * 31}, "audit_event_hashes_check"),
        ({"prev_hash": b"h" * 33}, "audit_event_hashes_check"),
    ],
)
async def test_an_entry_that_can_not_be_right_is_refused(
    change: dict[str, Any], rule: str, server: AsyncSession
) -> None:
    with pytest.raises(IntegrityError, match=rule):
        await add(server, replace(FIRST, **change))


async def test_a_number_is_used_only_once(server: AsyncSession) -> None:
    await add(server, FIRST)
    with pytest.raises(IntegrityError, match="audit_event_pkey"):
        await add(server, replace(FIRST, kind="signed_in"))


async def test_there_is_only_one_newest_entry(tables: None, migrator: AsyncEngine) -> None:
    async with migrator.connect() as connection:
        with pytest.raises(IntegrityError, match="audit_head_only_one"):
            await connection.execute(text("INSERT INTO audit_head SELECT seq + 1, hash FROM audit_head"))


@pytest.mark.usefixtures("one_entry")
async def test_the_tables_can_not_be_taken_away_while_there_is_an_entry(
    migrator: AsyncEngine, sql: Sql
) -> None:
    async with migrator.connect() as connection:
        with pytest.raises(DBAPIError, match="The audit log has entries"):
            await connection.run_sync(lambda sync: command.downgrade(database.migrations(sync), "0002"))
    assert await sql("SELECT seq FROM audit_event") == [(1,)]
