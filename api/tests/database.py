"""The test database. Nothing here can reach another one: the name is fixed."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from pydantic import SecretStr
from sqlalchemy import Connection, make_url, text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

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
    """Throw everything away and make it again. So it does not matter what an older test left behind."""
    engine = make_engine(address("db_migrate_url"))
    async with engine.begin() as connection:
        for table in await _tables(engine):
            await connection.execute(text(f'DROP TABLE "{table}" CASCADE'))
        # They would keep their old rights
        for function in await connection.scalars(
            text("SELECT oid::regprocedure::text FROM pg_proc WHERE pronamespace = 'public'::regnamespace")
        ):
            await connection.execute(text(f"DROP FUNCTION {function}"))
    async with engine.connect() as connection:
        await connection.run_sync(lambda sync: command.upgrade(migrations(sync), "head"))
    await engine.dispose()


async def change(*commands: str) -> None:
    """With the strong role, and saved. For what the server may not do, for example to make a row older."""
    engine = make_engine(address("db_migrate_url"))
    async with engine.begin() as connection:
        for one in commands:
            await connection.execute(text(one))
    await engine.dispose()


async def empty(engine: AsyncEngine) -> None:
    """Delete all rows, but keep the tables. Only for tests, so the guard of the audit log steps aside."""
    tables = [f'"{table}"' for table in await _tables(engine) if table != "alembic_version"]
    if not tables:
        return
    async with engine.begin() as connection:
        await guard(connection, on=False)
        await connection.execute(text(f"TRUNCATE {', '.join(tables)}"))
        # The rows that the migrations have put there
        await connection.execute(text("INSERT INTO audit_head VALUES (0, decode(repeat('00', 32), 'hex'))"))
        await connection.execute(text("INSERT INTO alert_channel (kind, enabled) VALUES ('email', true)"))
        await connection.execute(
            text("INSERT INTO alert_rule VALUES ('sign_in', true), ('sign_in_failed', true)")
        )
        await connection.execute(text("INSERT INTO joint_entry DEFAULT VALUES"))
        await guard(connection, on=True)


async def guard(connection: AsyncConnection, *, on: bool) -> None:
    """Switch the guard of the audit log on or off. Only the strong role can do that."""
    for table in ("audit_event", "audit_head"):
        await connection.execute(text(f"ALTER TABLE {table} {'ENABLE' if on else 'DISABLE'} TRIGGER USER"))


async def _tables(engine: AsyncEngine) -> list[str]:
    async with engine.connect() as connection:
        found = await connection.scalars(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))
        return list(found)
