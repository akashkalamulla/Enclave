"""Looks into the databases. Whatever is tried here is undone."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import database
from pydantic import SecretStr
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection
from sqlalchemy.sql import Executable
from tries.report import Report

from enclave.config import read_secrets
from enclave.db import make_engine
from enclave.owner import Owner

# The number that PostgreSQL gives this error
NOT_ALLOWED = "42501"
# How the owner looks into it. The SQL comes after it, in double quotes
TEST_DATABASE = f"docker compose exec postgres psql -U enclave -d {database.NAME} -c"


def address_of_enclave(secret: str) -> SecretStr:
    return read_secrets(secret)[secret]


@asynccontextmanager
async def connected(address: SecretStr) -> AsyncIterator[AsyncConnection]:
    """One connection. Nothing that is written with it is ever saved."""
    engine = make_engine(address)
    async with engine.connect() as connection:
        yield connection
        await connection.rollback()
    await engine.dispose()


async def one_value(question: str) -> Any:
    """What the test database answers."""
    async with connected(database.address("db_app_url")) as connection:
        return await connection.scalar(text(question))


async def try_and_undo(connection: AsyncConnection, command: Executable) -> tuple[str | None, str]:
    """The number and the words of the error, or no number when the database did it. Undone in every case."""
    point = await connection.begin_nested()
    try:
        await connection.execute(command)
    except DBAPIError as error:
        cause = error.orig.__cause__ if error.orig else None
        return getattr(cause, "sqlstate", None), f"refused, {cause}".splitlines()[0]
    finally:
        await point.rollback()
    return None, "the database did it"


async def owners_in_enclave() -> int:
    async with connected(address_of_enclave("db_app_url")) as connection:
        return await connection.scalar(select(func.count()).select_from(Owner)) or 0


async def fingerprint_of_enclave() -> dict[str, str]:
    """One value for each table of the database "enclave". It changes when any row changes.

    Only `timed_job` is left out: the owner's own worker writes there every minute.
    """
    prints: dict[str, str] = {}
    async with connected(address_of_enclave("db_migrate_url")) as connection:
        tables = await connection.scalars(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'timed_job'")
        )
        for table in list(tables):
            rows = f"SELECT md5(string_agg(t::text, '|' ORDER BY t::text)) FROM \"{table}\" AS t"
            prints[table] = await connection.scalar(text(rows)) or "no rows"
    return prints


class Enclave:
    """The owner's own database "enclave". Nothing here may change it."""

    def __init__(self) -> None:
        self._before: dict[str, str] = {}

    async def remember(self, report: Report) -> None:
        self._before = await fingerprint_of_enclave()

    async def compare(self, report: Report) -> None:
        report.step('I look at your own database "enclave" again.')
        now = await fingerprint_of_enclave()
        report.came_out(now == self._before, "Every table is the same as before")
