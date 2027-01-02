import asyncio
from collections.abc import AsyncIterator, Iterator
from typing import Any

import database
import httpx2
import pyotp
import pytest
import redis_server
from argon2 import PasswordHasher
from audit_log import commands_after_the_log
from fakes.phone import Clock, Phone
from fakes.turns import NoTurns
from fastapi import FastAPI
from helpers import EMAIL, PASSWORD, SETTINGS, Sql
from pydantic import SecretStr
from redis.asyncio import Redis
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from tries import looking, mail_worker, mailbox

from enclave.auth.passwords import Passwords
from enclave.auth.recovery import new_set
from enclave.db import make_engine
from enclave.main import create_app
from enclave.worker import postman, program


@pytest.fixture
async def migrator() -> AsyncIterator[AsyncEngine]:
    """The test database with the strong role, the one that makes tables."""
    engine = make_engine(database.address("db_migrate_url"))
    yield engine
    await engine.dispose()


@pytest.fixture
def clock() -> Clock:
    """The clock for the codes of the app. The times of a session come from the clock of the database."""
    return Clock()


@pytest.fixture
def redis_url() -> SecretStr:
    """For the server. Nobody answers there, and everything must work anyway.
    A file of tests can put the real one here."""
    return SETTINGS.redis_url


@pytest.fixture
async def app(clock: Clock, redis_url: SecretStr) -> AsyncIterator[FastAPI]:
    """The server with the test database, started and stopped like the real one.

    In every test it also watches that the audit log comes last.
    """
    own = {"db_app_url": database.address("db_app_url"), "redis_url": redis_url}
    app = create_app(SETTINGS.model_copy(update=own))
    app.state.clock = clock
    late = commands_after_the_log(app.state.sessions.kw["bind"])
    async with app.router.lifespan_context(app):
        yield app
    assert late == []


@pytest.fixture
def no_turns(app: FastAPI) -> None:
    """Any number of tries can wait in the database at the same moment."""
    app.state.turns = NoTurns()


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
def sql(tables: None, migrator: AsyncEngine) -> Sql:
    """Runs one command past the server and saves it. The tables are empty at the start."""

    async def run(command: str, **values: object) -> list[Any]:
        async with migrator.begin() as connection:
            result = await connection.execute(text(command), values)
            return list(result) if result.returns_rows else []

    return run


@pytest.fixture
async def redis() -> AsyncIterator[Redis]:
    """The real one, but only with our own number. It is empty at the start and at the end."""
    async with Redis.from_url(redis_server.address().get_secret_value()) as client:
        await client.flushdb()
        # The servers of the last test
        await redis_server.until_listeners(client, 0)
        yield client
        await client.flushdb()


@pytest.fixture(scope="session")
def password_hash() -> str:
    return PasswordHasher().hash(PASSWORD)


@pytest.fixture
async def phone(app: FastAPI, sql: Sql, clock: Clock, password_hash: str) -> Phone:
    """The owner has finished the setup: EMAIL, PASSWORD, and this phone. No code was used yet."""
    key = pyotp.random_base32()
    await sql(
        """
        INSERT INTO owner (email, password_hash, totp_secret_enc, totp_last_step, setup_finished_at)
        VALUES (:email, :password_hash, :locked, 0, now())
        """,
        email=EMAIL,
        password_hash=password_hash,
        locked=app.state.server_key.seal(key.encode(), "totp"),
    )
    return Phone(key, clock)


@pytest.fixture(scope="session")
def _a_set_of_codes() -> dict[str, str]:
    """Made only once: ten codes are ten slow calculations."""
    return asyncio.run(new_set(Passwords().take_place()))


@pytest.fixture
async def recovery_codes(phone: Phone, sql: Sql, _a_set_of_codes: dict[str, str]) -> list[str]:
    """The ten codes of this owner, as the page has shown them. None was used yet."""
    for hashed in _a_set_of_codes.values():
        await sql("INSERT INTO recovery_code (code_hash) VALUES (:hashed)", hashed=hashed)
    return list(_a_set_of_codes)


@pytest.fixture
def calculations(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Grows with every calculation of Argon2id: they are slow, so nobody may cause one for free."""
    done: list[str] = []

    def count(name: str) -> None:
        real = getattr(PasswordHasher, name)

        def counted(*args: Any, **more: Any) -> Any:
            done.append(name)
            return real(*args, **more)

        monkeypatch.setattr(PasswordHasher, name, counted)

    count("hash")
    count("verify")
    return done


@pytest.fixture
def an_enclave_that_stays(_migrated: None, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """For a script of the owner. As "enclave" it gets another database: one that stays as it is."""

    async def fingerprint() -> dict[str, str]:
        return {"owner": "the same"}

    monkeypatch.setattr(looking, "fingerprint_of_enclave", fingerprint)
    yield
    asyncio.run(database.rebuild())


@pytest.fixture
def quick_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    """For a script of the owner. The worker looks all the time, so the script waits less.
    The owner sees it with the real times."""
    monkeypatch.setattr(postman, "LOOK_SECONDS", 0.2)
    monkeypatch.setattr(program, "TICK_SECONDS", 0.2)
    monkeypatch.setattr(mail_worker, "A_MOMENT", 0.8)


@pytest.fixture
def made_up_addresses(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    """Every email address that a script has made up, the first one first. At the end, all emails to them
    are deleted again: it is the owner's own test mailbox."""
    taken: list[str] = []
    real = mailbox.new_address

    def noted() -> str:
        taken.append(real())
        return taken[-1]

    monkeypatch.setattr(mailbox, "new_address", noted)
    yield taken
    for address in taken:
        httpx2.delete(f"{mailbox.API}search", params={"query": f'to:"{address}"'}).raise_for_status()


@pytest.fixture
def commands(app: FastAPI) -> Iterator[list[str]]:
    """Grows with every SQL command of the server."""
    done: list[str] = []

    def count(connection: object, cursor: object, command: str, *more: object) -> None:
        done.append(command)

    engine = app.state.sessions.kw["bind"].sync_engine
    event.listen(engine, "before_cursor_execute", count)
    yield done
    event.remove(engine, "before_cursor_execute", count)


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
