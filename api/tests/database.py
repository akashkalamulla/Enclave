"""The test database. Nothing here can reach another one: the name is fixed."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from pydantic import SecretStr
from sqlalchemy import Connection, make_url, text
from sqlalchemy.ext.asyncio import AsyncEngine

from enclave.config import read_secrets
from enclave.db import make_engine

NAME = "enclave_test"
ALEMBIC = Path(__file__).parents[1] / "alembic.ini"


def address(secret: str, *, host: str | None = None, port: int | None = None) -> SecretStr:
    """The address in this secret file, but always in the test database. Host and port only for a fake."""
    url = make_url(read_secrets(secret)[secret].get_secret_value())
    url = url.set(database=NAME, host=host or url.host, port=port or url.port)
    return SecretStr(url.render_as_string(hide_password=False))


def migrations(connection: Connection) -> Config:
    """The settings of Alembic, so that it works through this connection."""
    config = Config(ALEMBIC)
    config.attributes["connection"] = connection
    return config


async def rebuild() -> None:
    """Throw all tables away and make them again. So it does not matter what an older test left behind."""
    engine = make_engine(address("db_migrate_url"))
    async with engine.begin() as connection:
        for table in await _tables(engine):
            await connection.execute(text(f'DROP TABLE "{table}" CASCADE'))
    async with engine.connect() as connection:
        await connection.run_sync(lambda sync: command.upgrade(migrations(sync), "head"))
    await engine.dispose()


async def empty(engine: AsyncEngine) -> None:
    """Delete all rows, but keep the tables."""
    if tables := [f'"{table}"' for table in await _tables(engine) if table != "alembic_version"]:
        async with engine.begin() as connection:
            await connection.execute(text(f"TRUNCATE {', '.join(tables)}"))


async def _tables(engine: AsyncEngine) -> list[str]:
    async with engine.connect() as connection:
        found = await connection.scalars(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))
        return list(found)
