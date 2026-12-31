import database
import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from enclave import db

# What the server may do with the rows of each table. Every table is here, also one without any right.
# A new table makes this test fail until somebody has decided about it.
SERVER_MAY = {
    "alembic_version": set[str](),
    "owner": {"SELECT", "INSERT", "UPDATE"},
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
