import asyncio
import time
from typing import Annotated

import database
import pytest
from fakes.door import Door
from fastapi import Depends, FastAPI, HTTPException
from helpers import SETTINGS, get
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from enclave import db
from enclave.db import DbSession
from enclave.errors import Refused
from enclave.main import create_app

NO = {"code": "wrong_sign_in"}


async def write(session: AsyncSession, value: str) -> None:
    await session.execute(text("INSERT INTO note VALUES (:value)"), {"value": value})


async def notes(migrator: AsyncEngine) -> list[str]:
    async with migrator.connect() as connection:
        return list(await connection.scalars(text("SELECT text FROM note")))


@pytest.mark.usefixtures("note")
async def test_what_a_request_writes_is_saved(app: FastAPI, migrator: AsyncEngine) -> None:
    @app.get("/save")
    async def save(session: DbSession) -> None:
        await write(session, "one")

    assert (await get(app, "/save")).status_code == 200
    assert await notes(migrator) == ["one"]


@pytest.mark.usefixtures("note")
@pytest.mark.parametrize(("error", "status"), [(ValueError(), 500), (HTTPException(404), 404)])
async def test_an_error_undoes_everything(
    error: Exception, status: int, app: FastAPI, migrator: AsyncEngine
) -> None:
    @app.get("/break")
    async def break_after_writing(session: DbSession) -> None:
        await write(session, "one")
        raise error

    assert (await get(app, "/break")).status_code == status
    assert await notes(migrator) == []


@pytest.mark.usefixtures("note")
async def test_a_route_says_no_and_what_it_wrote_stays(app: FastAPI, migrator: AsyncEngine) -> None:
    @app.get("/sign-in")
    async def sign_in(session: DbSession) -> None:
        await write(session, "login attempt")
        raise Refused(401, "wrong_sign_in")

    answer = await get(app, "/sign-in")
    assert (answer.status_code, answer.json()) == (401, NO)
    assert await notes(migrator) == ["login attempt"]


@pytest.mark.usefixtures("note")
async def test_a_check_before_the_route_says_no_and_what_it_wrote_stays(
    app: FastAPI, migrator: AsyncEngine
) -> None:
    async def gate(session: DbSession) -> None:
        await write(session, "login attempt")
        raise Refused(401, "wrong_sign_in")

    @app.get("/sign-in")
    async def sign_in(session: DbSession, passed: Annotated[None, Depends(gate)]) -> None:
        await write(session, "must never be here")

    answer = await get(app, "/sign-in")
    assert (answer.status_code, answer.json()) == (401, NO)
    assert await notes(migrator) == ["login attempt"]


@pytest.mark.usefixtures("note")
@pytest.mark.parametrize("says_no", [False, True])
async def test_when_the_saving_fails_the_answer_is_an_error(
    says_no: bool, app: FastAPI, migrator: AsyncEngine
) -> None:
    @app.get("/double")
    async def double(session: DbSession) -> None:
        await write(session, "one")
        await write(session, "one")
        if says_no:
            raise Refused(401, "wrong_sign_in")

    answer = await get(app, "/double")
    assert (answer.status_code, answer.json()["code"]) == (500, "internal_error")
    assert await notes(migrator) == []


@pytest.mark.usefixtures("note")
async def test_an_sql_error_shows_no_value_in_the_log(
    app: FastAPI, capsys: pytest.CaptureFixture[str]
) -> None:
    @app.get("/double")
    async def double(session: DbSession) -> None:
        await write(session, "anna@example.com")
        await write(session, "anna@example.com")

    assert "anna" not in (await get(app, "/double")).text
    log = "".join(capsys.readouterr())
    assert "request_failed" in log and "anna" not in log


async def test_an_sql_error_does_not_repeat_the_values_of_the_command() -> None:
    engine = db.make_engine(database.address("db_app_url"))
    with pytest.raises(DBAPIError) as error:
        async with engine.connect() as connection:
            await connection.execute(
                text("INSERT INTO nowhere VALUES (:value)"), {"value": "anna@example.com"}
            )
    assert "nowhere" in str(error.value) and "anna" not in str(error.value)
    await engine.dispose()


async def test_the_server_is_healthy_only_while_the_database_answers() -> None:
    async with Door("postgres", 5432) as door:
        url = database.address("db_app_url", host="127.0.0.1", port=door.port)
        app = create_app(SETTINGS.model_copy(update={"db_app_url": url}))

        async def health() -> int:
            start = time.monotonic()
            answer = await get(app, "/api/v1/healthz")
            assert time.monotonic() - start < 3
            return answer.status_code

        async with app.router.lifespan_context(app):
            assert await health() == 200
            # A quick restart of the database that no request has noticed
            await door.shut()
            await door.open()
            assert await health() == 200
            await door.shut()
            assert await health() == 503
            await door.open()
            assert await health() == 200
            door.jam()
            assert await health() == 503
            await door.open()
            assert await health() == 200


async def test_a_command_that_takes_too_long_is_stopped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(db, "COMMAND_SECONDS", 0.2)
    engine = db.make_engine(database.address("db_app_url"))
    with pytest.raises(Exception, match="statement timeout"):
        async with asyncio.timeout(5), engine.connect() as connection:
            await connection.execute(text("SELECT pg_sleep(10)"))
    await engine.dispose()


async def test_a_database_that_hangs_does_not_hold_a_request_for_ever(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(db, "SILENCE_SECONDS", 0.2)
    async with Door("postgres", 5432) as door:
        engine = db.make_engine(database.address("db_app_url", host="127.0.0.1", port=door.port))
        async with asyncio.timeout(5):
            with pytest.raises(TimeoutError):
                async with engine.connect() as connection:
                    door.jam()
                    await connection.execute(text("SELECT 1"))
        await engine.dispose()


async def test_connecting_has_an_end(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(db, "CONNECT_SECONDS", 0.2)
    async with Door("postgres", 5432) as door:
        door.jam()
        engine = db.make_engine(database.address("db_app_url", host="127.0.0.1", port=door.port))
        async with asyncio.timeout(3):
            with pytest.raises(TimeoutError):
                await engine.connect()
        await engine.dispose()


async def test_waiting_for_a_free_connection_has_an_end(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(db, "CONNECTIONS", 1)
    monkeypatch.setattr(db, "FREE_CONNECTION_SECONDS", 0.2)
    engine = db.make_engine(database.address("db_app_url"))
    async with asyncio.timeout(5), engine.connect():
        with pytest.raises(Exception, match="QueuePool limit"):
            await engine.connect()
    await engine.dispose()


async def test_a_forgotten_transaction_does_not_hold_its_locks_for_ever(migrator: AsyncEngine) -> None:
    async with migrator.connect() as connection:
        assert await connection.scalar(text("SHOW idle_in_transaction_session_timeout")) == "1min"


async def test_postgresql_writes_no_rows_and_no_commands_into_its_log(migrator: AsyncEngine) -> None:
    # Its normal log holds the whole refused row, for example with the email address
    async with migrator.connect() as connection:
        assert await connection.scalar(text("SHOW log_error_verbosity")) == "terse"
        assert await connection.scalar(text("SHOW log_min_error_statement")) == "panic"
        assert await connection.scalar(text("SHOW log_statement")) == "none"
