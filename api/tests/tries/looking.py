"""Looks into the databases, and never writes."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from pydantic import SecretStr
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncConnection

from enclave.config import read_secrets
from enclave.db import make_engine
from enclave.owner import Owner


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


async def owners_in_enclave() -> int:
    async with connected(address_of_enclave("db_app_url")) as connection:
        return await connection.scalar(select(func.count()).select_from(Owner)) or 0


async def fingerprint_of_enclave() -> dict[str, str]:
    """One value for each table of the database "enclave". It changes when any row changes."""
    prints: dict[str, str] = {}
    async with connected(address_of_enclave("db_migrate_url")) as connection:
        tables = await connection.scalars(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))
        for table in list(tables):
            rows = f"SELECT md5(string_agg(t::text, '|' ORDER BY t::text)) FROM \"{table}\" AS t"
            prints[table] = await connection.scalar(text(rows)) or "no rows"
    return prints
