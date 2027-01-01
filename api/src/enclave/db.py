"""The way to the database. Only this file knows how to connect."""

from collections.abc import AsyncIterator, Callable
from datetime import datetime
from typing import Annotated, ClassVar

from fastapi import Depends, Request
from pydantic import SecretStr
from sqlalchemy import DateTime, MetaData, Text, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from enclave.errors import Refused
from enclave.health import Check
from enclave.news import News, telling_session

# Every wait has an end. Otherwise one slow command could stop the whole server
CONNECT_SECONDS = 5
FREE_CONNECTION_SECONDS = 5
CONNECTIONS = 10
COMMAND_SECONDS = 30
# The database stops a slow command itself. This one is for a database that says nothing at all
SILENCE_SECONDS = 35
IDLE_TRANSACTION_SECONDS = 60
# For a migration: everybody who needs the table waits behind a migration that waits. So it gives up soon
LOCK_SECONDS = 5


class Base(DeclarativeBase):
    """Every table of Enclave."""

    # Text without a limit, and every time with its time zone
    type_annotation_map: ClassVar = {str: Text(), datetime: DateTime(timezone=True)}
    # The names that PostgreSQL would give. With a fixed name, a later migration can change a rule
    metadata = MetaData(
        naming_convention={
            "pk": "%(table_name)s_pkey",
            "fk": "%(table_name)s_%(column_0_N_name)s_fkey",
            "uq": "%(table_name)s_%(column_0_N_name)s_key",
            "ix": "%(table_name)s_%(column_0_N_name)s_idx",
            "ck": "%(table_name)s_%(constraint_name)s_check",
        }
    )


def make_engine(url: SecretStr) -> AsyncEngine:
    """The connections to the database. It connects only when somebody asks something."""
    return create_async_engine(
        url.get_secret_value(),
        pool_size=CONNECTIONS,
        max_overflow=0,
        pool_timeout=FREE_CONNECTION_SECONDS,
        # Asks an old connection first if it still works. So the server recovers without a restart
        pool_pre_ping=True,
        # The values of a command never get into the text of an error
        hide_parameters=True,
        connect_args={
            "timeout": CONNECT_SECONDS,
            "command_timeout": SILENCE_SECONDS,
            "server_settings": {
                "application_name": "enclave",
                "statement_timeout": f"{round(COMMAND_SECONDS * 1000)}ms",
                "idle_in_transaction_session_timeout": f"{IDLE_TRANSACTION_SECONDS}s",
            },
        },
    )


def make_sessions(engine: AsyncEngine, tell: Callable[[News], None]) -> async_sessionmaker[AsyncSession]:
    """Each session calls `tell` for every entry that it has saved in the log. It must not wait."""
    return async_sessionmaker(engine, expire_on_commit=False, sync_session_class=telling_session(tell))


async def db_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Everything that one request writes belongs together: all of it is saved, or nothing.

    When the route is done, it is saved. When it breaks, it is undone. `Refused` is the "no" that is saved.
    """
    no: Refused | None = None
    async with request.app.state.sessions.begin() as session:
        try:
            yield session
        except Refused as refused:
            # Held back until the end of the block has saved. If the saving fails, that error is the answer
            no = refused
    if no:
        raise no


# scope="function": FastAPI saves first and answers then. Without it, the answer goes out first,
# and the browser hears "saved" also when the saving fails.
# After that the session is closed, so an answer that is streamed must load what it needs before.
DbSession = Annotated[AsyncSession, Depends(db_session, scope="function")]


def database_answers(engine: AsyncEngine) -> Check:
    """The health check of the database."""

    async def check() -> bool:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        return True

    return check
