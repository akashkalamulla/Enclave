from collections.abc import Callable

import database
import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from enclave import db

# What the server may do with the rows of each table. Every table is here, also one without any right.
# A new table makes this test fail until somebody has decided about it.
# "UPDATE used_at" means: only this column may change.
SERVER_MAY = {
    "alembic_version": set[str](),
    "owner": {"SELECT", "INSERT", "UPDATE"},
    "session": {"SELECT", "INSERT", "UPDATE last_active_at", "UPDATE revoked_at"},
    "recovery_code": {"SELECT", "INSERT", "UPDATE used_at"},
    "login_attempt": {"INSERT"},
    "audit_event": {"SELECT", "INSERT"},
    "audit_head": {"SELECT", "UPDATE seq", "UPDATE hash"},
    "alert": {"SELECT", "INSERT"},
    # The switches stay as they are until a route asks for the passkey first (feature 7)
    "alert_channel": {"SELECT", "UPDATE verified_at"},
    "alert_rule": {"SELECT"},
    "alert_delivery": {
        "SELECT",
        "INSERT",
        "UPDATE attempts",
        "UPDATE next_try_at",
        "UPDATE delivered_at",
        "UPDATE sent_as",
        "UPDATE latency_ms",
    },
    "timed_job": {
        "SELECT",
        "INSERT",
        "UPDATE last_run_at",
        "UPDATE running_until",
        "UPDATE run",
        "UPDATE failures",
        "UPDATE next_try_at",
    },
}


@pytest.mark.usefixtures("tables")
async def test_the_server_may_do_only_what_is_on_the_list(migrator: AsyncEngine) -> None:
    async with migrator.connect() as connection:
        rows = await connection.execute(
            text(
                """
                SELECT tablename, privilege_type FROM pg_tables
                LEFT JOIN information_schema.role_table_grants
                  ON table_schema = schemaname AND table_name = tablename AND grantee = 'enclave_app'
                WHERE schemaname = 'public'
                UNION
                -- This view repeats a right on the whole table for each column. Only the others are wanted
                SELECT table_name, privilege_type || ' ' || column_name
                FROM information_schema.column_privileges AS on_column
                WHERE table_schema = 'public' AND grantee = 'enclave_app' AND NOT EXISTS (
                  SELECT FROM information_schema.role_table_grants AS on_table
                  WHERE on_table.table_schema = on_column.table_schema
                    AND on_table.table_name = on_column.table_name
                    AND on_table.grantee = on_column.grantee
                    AND on_table.privilege_type = on_column.privilege_type
                )
                """
            )
        )
        found: dict[str, set[str]] = {}
        for table, right in rows:
            found.setdefault(table, set()).update({right} - {None})
    assert found == SERVER_MAY


@pytest.mark.parametrize(
    "command",
    [
        "CREATE TABLE another (a int)",
        "ALTER TABLE owner ADD COLUMN another int",
        "ALTER TABLE owner DROP CONSTRAINT owner_password_hashed_check",
        "DROP TABLE owner",
        "DROP INDEX owner_only_one",
        "TRUNCATE owner",
        "UPDATE alembic_version SET version_num = 'x'",
    ],
)
async def test_the_server_can_not_change_a_table(command: str, server: AsyncSession) -> None:
    with pytest.raises(DBAPIError, match=r"permission denied|must be owner"):
        await server.execute(text(command))


@pytest.mark.usefixtures("tables")
async def test_the_tables_in_the_code_and_in_the_database_are_the_same(migrator: AsyncEngine) -> None:
    def differences(connection: Connection) -> list[object]:
        context = MigrationContext.configure(connection, opts={"compare_server_default": True})
        return list(compare_metadata(context, db.Base.metadata))

    async with migrator.connect() as connection:
        assert await connection.run_sync(differences) == []


@pytest.mark.usefixtures("tables")
async def test_every_migration_can_be_undone_and_made_again(migrator: AsyncEngine) -> None:
    async with migrator.connect() as connection:
        await connection.run_sync(lambda sync: command.downgrade(database.migrations(sync), "base"))
        left = await connection.scalars(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))
        assert list(left) == ["alembic_version"]
    async with migrator.connect() as connection:
        await connection.run_sync(lambda sync: command.upgrade(database.migrations(sync), "head"))
        await connection.execute(text("SELECT id FROM owner"))


async def go(migrator: AsyncEngine, how: Callable[[Config, str], None], to: str) -> None:
    async with migrator.connect() as connection:
        await connection.run_sync(lambda sync: how(database.migrations(sync), to))


@pytest.mark.usefixtures("tables")
async def test_an_owner_survives_the_way_down_and_up_again(migrator: AsyncEngine) -> None:
    await go(migrator, command.downgrade, "0001")
    async with migrator.begin() as connection:
        await connection.execute(
            text("INSERT INTO owner (email, password_hash) VALUES ('anna@example.com', '$argon2id$x')")
        )
    await go(migrator, command.upgrade, "head")
    await go(migrator, command.downgrade, "0001")
    await go(migrator, command.upgrade, "head")
    async with migrator.connect() as connection:
        owner = (await connection.execute(text("SELECT * FROM owner"))).one()
    assert owner.email == "anna@example.com"
    assert (owner.wrong_codes, owner.setup_finished_at, owner.totp_secret_enc) == (0, None, None)
    assert owner.alerts_seen_up_to == 0


@pytest.mark.usefixtures("tables")
async def test_the_alerts_begin_with_the_email_and_every_switch_on(migrator: AsyncEngine) -> None:
    await go(migrator, command.downgrade, "0003")
    await go(migrator, command.upgrade, "head")
    async with migrator.connect() as connection:
        channels = await connection.execute(text("SELECT kind, enabled, verified_at FROM alert_channel"))
        assert list(channels) == [("email", True, None)]
        switches = await connection.execute(text("SELECT name, enabled FROM alert_rule ORDER BY name"))
        assert list(switches) == [("sign_in", True), ("sign_in_failed", True)]


@pytest.mark.usefixtures("tables")
async def test_a_migration_does_not_wait_for_a_lock_for_ever(
    migrator: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(db, "LOCK_SECONDS", 0.2)
    async with migrator.connect() as holder, migrator.connect() as connection:
        await holder.execute(text("LOCK TABLE owner IN ACCESS SHARE MODE"))
        with pytest.raises(DBAPIError, match="lock timeout"):
            await connection.run_sync(lambda sync: command.downgrade(database.migrations(sync), "base"))
    async with migrator.connect() as connection:
        await connection.execute(text("SELECT id FROM owner"))
