"""Alembic runs this file for every command, for example `alembic upgrade head`."""

import asyncio
import logging

from alembic import context
from sqlalchemy import Connection, text

# Every file with a table must be named here. Otherwise Alembic thinks that its table is not wanted any more
import enclave.alert_tables
import enclave.auth.recovery
import enclave.auth.sessions
import enclave.auth.traces
import enclave.auth.tries
import enclave.events
import enclave.jobs
import enclave.owner  # noqa: F401
from enclave.config import read_secrets
from enclave.db import LOCK_SECONDS, Base, make_engine


def migrate(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata, compare_server_default=True)
    # All or nothing: when one step breaks, the database is as before
    with context.begin_transaction():
        connection.execute(text(f"SET LOCAL lock_timeout = '{round(LOCK_SECONDS * 1000)}ms'"))
        context.run_migrations()


async def migrate_enclave() -> None:
    engine = make_engine(read_secrets("db_migrate_url")["db_migrate_url"])
    async with engine.connect() as connection:
        await connection.run_sync(migrate)
    await engine.dispose()


# A test hands over its own connection, to the test database
if from_a_test := context.config.attributes.get("connection"):
    migrate(from_a_test)
else:
    logging.basicConfig(format="%(message)s")
    logging.getLogger("alembic").setLevel(logging.INFO)
    asyncio.run(migrate_enclave())
