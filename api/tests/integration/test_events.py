import asyncio
import random
from enum import StrEnum
from typing import Any
from uuid import UUID

import database
import pytest
from audit_log import commands_after_the_log, whole_log
from fastapi import FastAPI
from helpers import Sql
from sqlalchemy import text
from sqlalchemy.exc import NoResultFound
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from enclave.db import make_engine
from enclave.events import Actor, Group, Kind, Result, record_event

pytestmark = pytest.mark.usefixtures("tables")


class Word(StrEnum):
    FIXED = "a_fixed_word"


@pytest.fixture
def sessions(app: FastAPI) -> async_sessionmaker[AsyncSession]:
    found: async_sessionmaker[AsyncSession] = app.state.sessions
    return found


async def test_entries_are_counted_from_one_and_hold_on_to_each_other(
    sessions: async_sessionmaker[AsyncSession], sql: Sql
) -> None:
    async with sessions.begin() as session:
        await record_event(session, Kind.SETUP_STARTED, Actor.UNKNOWN, None)
        await record_event(session, Kind.AUTHENTICATOR_ADDED, Actor.OWNER, None)
    async with sessions.begin() as session:
        await record_event(session, Kind.TRIPWIRE_FIRED, Actor.UNKNOWN, "203.0.113.7", tries=3)
    entries = await whole_log(sql)
    assert [(one.seq, one.kind, one.actor, one.result, one.ip, one.details) for one in entries] == [
        (1, "setup_started", "unknown", "ok", None, {}),
        (2, "authenticator_added", "owner", "ok", None, {}),
        (3, "tripwire_fired", "unknown", "blocked", "203.0.113.7", {"tries": 3}),
    ]
    assert all(one.format == 1 and (one.device, one.country) == (None, None) for one in entries)


async def test_what_is_undone_leaves_no_gap(sessions: async_sessionmaker[AsyncSession], sql: Sql) -> None:
    for undo in (False, True, True, False):
        async with sessions() as session:
            await record_event(session, Kind.SIGNED_OUT, Actor.OWNER, None)
            await (session.rollback() if undo else session.commit())
    assert [entry.seq for entry in await whole_log(sql)] == [1, 2]


async def test_many_at_the_same_moment_make_one_chain(
    sessions: async_sessionmaker[AsyncSession], sql: Sql
) -> None:
    async def one(number: int) -> None:
        async with sessions() as session:
            await session.execute(text("SELECT 1"))
            await record_event(session, Kind.SIGNED_IN, Actor.OWNER, None, number=number)
            await asyncio.sleep(random.uniform(0, 0.01))  # noqa: S311, only to mix them
            await (session.rollback() if number % 5 == 0 else session.commit())

    async with asyncio.timeout(20):
        await asyncio.gather(*(one(number) for number in range(50)))
    entries = await whole_log(sql)
    assert [entry.seq for entry in entries] == list(range(1, 41))
    assert {entry.details["number"] for entry in entries} == {n for n in range(50) if n % 5}
    # The times stand in the order of the numbers
    assert [entry.at for entry in entries] == sorted(entry.at for entry in entries)


async def test_the_hash_also_fits_when_the_database_has_another_time_zone(
    sessions: async_sessionmaker[AsyncSession], sql: Sql
) -> None:
    async with sessions.begin() as session:
        await session.execute(text("SET LOCAL TIME ZONE 'Asia/Colombo'"))
        await record_event(session, Kind.SIGNED_IN, Actor.OWNER, None, zz=1, b=2, aaa=Word.FIXED)
    (entry,) = await whole_log(sql)
    assert entry.details == {"zz": 1, "b": 2, "aaa": "a_fixed_word"}


async def test_fixed_words_numbers_yes_or_no_and_ids_may_get_in(
    sessions: async_sessionmaker[AsyncSession], sql: Sql
) -> None:
    file = UUID("0199c5a4-0000-7000-8000-000000000001")
    async with sessions.begin() as session:
        await record_event(
            session,
            Kind.SIGNED_IN,
            Actor.OWNER,
            None,
            word=Word.FIXED,
            number=8,
            yes=True,
            no=False,
            file=file,
        )
    (entry,) = await whole_log(sql)
    assert entry.details == {
        "word": "a_fixed_word",
        "number": 8,
        "yes": True,
        "no": False,
        "file": "0199c5a4-0000-7000-8000-000000000001",
    }


@pytest.mark.parametrize(
    "private",
    ["passport.pdf", "a_fixed_word", ["passport.pdf"], {"name": "passport.pdf"}, b"passport.pdf", 1.5, None],
    ids=lambda private: type(private).__name__,
)
async def test_everything_else_is_refused_while_the_server_runs(
    private: Any, sessions: async_sessionmaker[AsyncSession], sql: Sql
) -> None:
    with pytest.raises(TypeError, match="may get into the audit log") as refused:
        async with sessions.begin() as session:
            await record_event(session, Kind.SIGNED_IN, Actor.OWNER, None, number=1, name=private)
    # The error must not carry it into another log
    assert "passport" not in str(refused.value) and "a_fixed_word" not in str(refused.value)
    assert await whole_log(sql) == []


async def test_a_plain_text_is_no_actor(sessions: async_sessionmaker[AsyncSession], sql: Sql) -> None:
    somebody: Any = "anna@example.com"
    with pytest.raises(TypeError, match="may get into the audit log"):
        async with sessions.begin() as session:
            await record_event(session, Kind.SIGNED_IN, somebody, None)
    assert await whole_log(sql) == []


@pytest.mark.parametrize(
    "no_address", ["passport.pdf", "anna@example.com", "", "203.0.113.7:80", "2001:db8:1:2:3:4:5:6"]
)
async def test_the_field_for_the_address_takes_nothing_else_and_only_the_form_that_counts(
    no_address: str, sessions: async_sessionmaker[AsyncSession], sql: Sql
) -> None:
    with pytest.raises(TypeError, match="may get into the audit log") as refused:
        async with sessions.begin() as session:
            await record_event(session, Kind.SIGNED_IN, Actor.OWNER, no_address)
    assert not no_address or no_address not in str(refused.value)
    assert await whole_log(sql) == []


async def test_without_the_place_of_the_newest_entry_nothing_goes_on(
    sessions: async_sessionmaker[AsyncSession], sql: Sql
) -> None:
    await sql("ALTER TABLE audit_head DISABLE TRIGGER USER")
    await sql("DELETE FROM audit_head")
    with pytest.raises(NoResultFound):
        async with sessions.begin() as session:
            await session.execute(
                text(
                    "INSERT INTO login_attempt (starts_at, method, result)"
                    " VALUES (now(), 'password_totp', 'signed_in')"
                )
            )
            await record_event(session, Kind.SIGNED_IN, Actor.OWNER, None)
    assert await sql("SELECT * FROM login_attempt") == await sql("SELECT * FROM audit_event") == []


@pytest.mark.usefixtures("phone")
async def test_without_a_yes_it_writes_nothing_after_the_same_work(
    sessions: async_sessionmaker[AsyncSession], sql: Sql, commands: list[str]
) -> None:
    """So the time tells nobody if the log got an entry."""
    work = []
    for only_if in (True, False, True):
        commands.clear()
        async with sessions.begin() as session:
            await record_event(session, Kind.TRIPWIRE_FIRED, Actor.UNKNOWN, None, only_if=only_if, number=1)
        work.append(list(commands))
    assert len(work[0]) >= 3 and work[0] == work[1] == work[2]
    assert [entry.seq for entry in await whole_log(sql)] == [1, 2]
    assert await sql("SELECT audit_seq FROM alert ORDER BY audit_seq") == [(1,), (2,)]


def test_every_kind_has_a_group_and_a_result() -> None:
    assert {kind.group for kind in Kind} == set(Group)
    assert {kind.result for kind in Kind} == set(Result)
    assert all(kind == kind.name.lower() for kind in Kind)


async def test_a_command_after_the_log_is_noticed() -> None:
    # Not the engine of `app`: that fixture would rightly complain about this test
    engine = make_engine(database.address("db_app_url"))
    late = commands_after_the_log(engine)
    async with AsyncSession(engine) as session:
        await session.execute(text("SELECT 1"))
        await record_event(session, Kind.SIGNED_IN, Actor.OWNER, None)
        await record_event(session, Kind.SIGNED_OUT, Actor.OWNER, None)
        await session.commit()
        await session.execute(text("SELECT 2"))
        assert late == []
        await record_event(session, Kind.SIGNED_IN, Actor.OWNER, None)
        await session.execute(text("SELECT 3"))
    await engine.dispose()
    assert late == ["SELECT 3"]
