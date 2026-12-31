import asyncio
from collections.abc import AsyncIterator

import database
import pytest
from fastapi import FastAPI
from helpers import SETTINGS
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from enclave.db import make_engine
from enclave.main import create_app


@pytest.fixture
async def migrator() -> AsyncIterator[AsyncEngine]:
    """The test database with the strong role, the one that makes tables."""
    engine = make_engine(database.address("db_migrate_url"))
    yield engine
    await engine.dispose()


@pytest.fixture
async def app() -> AsyncIterator[FastAPI]:
    """The server with the test database, started and stopped like the real one."""
    app = create_app(SETTINGS.model_copy(update={"db_app_url": database.address("db_app_url")}))
    async with app.router.lifespan_context(app):
        yield app


@pytest.fixture(scope="session")
def _migrated() -> None:
    asyncio.run(database.rebuild())


@pytest.fixture
async def tables(_migrated: None, migrator: AsyncEngine) -> None:
    """All tables of Enclave, without any row."""
    await database.empty(migrator)


@pytest.fixture
async def server(tables: None) -> AsyncIterator[AsyncSession]:
    """A session with the weak role of the server. What a test writes with it is undone at the end."""
    engine = make_engine(database.address("db_app_url"))
    async with AsyncSession(engine, expire_on_commit=False) as session:
        yield session
    await engine.dispose()


@pytest.fixture
async def note(migrator: AsyncEngine) -> AsyncIterator[None]:
    """A small table for tests that only want to write something."""
    async with migrator.begin() as connection:
        await connection.execute(text("DROP TABLE IF EXISTS note"))
        # The database looks for doubles only at the very end, so a test can make the saving itself fail
        await connection.execute(text("CREATE TABLE note (text text UNIQUE DEFERRABLE INITIALLY DEFERRED)"))
        await connection.execute(text("GRANT SELECT, INSERT ON note TO enclave_app"))
    yield
    async with migrator.begin() as connection:
        await connection.execute(text("DROP TABLE note"))
