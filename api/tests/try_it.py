"""The owner tries a feature without a page (D31). Each step says in plain words what it does and what it saw.

docker compose exec api python tests/try_it.py 2

It works as often as you like. What it writes goes only into the test database, and is undone.
"""

import asyncio
import sys
import tempfile
import urllib.request
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from json import load
from pathlib import Path
from urllib.error import HTTPError

import database
from alembic.config import Config
from alembic.script import ScriptDirectory
from pydantic import SecretStr
from sqlalchemy import func, insert, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection
from sqlalchemy.sql import Executable

from enclave.config import SettingsError, load_settings, read_secrets
from enclave.db import make_engine
from enclave.owner import Owner

# The numbers that PostgreSQL gives its errors
NOT_ALLOWED, ALREADY_THERE, AGAINST_A_RULE = "42501", "23505", "23514"


class Report:
    """What the owner reads."""

    def __init__(self) -> None:
        self.wrong = 0
        self._steps = 0

    def step(self, title: str) -> None:
        self._steps += 1
        print(f"\n{self._steps}. {title}")

    def came_out(self, good: bool, words: str) -> None:
        self.wrong += not good
        print(f"   {' ok  ' if good else 'WRONG'} {words}")

    def say(self, words: str) -> None:
        print(f"         {words}")


type Step = Callable[[Report], Awaitable[None]]


# Feature 2: the database


async def server_is_healthy(report: Report) -> None:
    report.step("I ask the running server if it is healthy. It asks the database first.")
    word = ask_the_server()
    report.came_out(word == "ok", f'It says: "{word}"')


async def tables_are_up_to_date(report: Report) -> None:
    report.step('Does the database "enclave" have the newest tables?')
    newest = ScriptDirectory.from_config(Config(database.ALEMBIC)).get_current_head()
    async with connected(address_of_enclave("db_migrate_url")) as connection:
        found = await connection.scalar(text("SELECT version_num FROM alembic_version"))
    report.came_out(found == newest, f"It has migration {found}. The newest one is {newest}")


async def server_can_not_change_a_table(report: Report) -> None:
    report.step(
        'In "enclave", I use the role of the server and try what it must not do. Each try must be refused.'
    )
    async with connected(address_of_enclave("db_app_url")) as connection:
        for command in (
            "CREATE TABLE burglar (note text)",
            "ALTER TABLE owner ADD COLUMN burglar text",
            "DROP TABLE owner",
            "DELETE FROM owner",
        ):
            await must_be_refused(report, connection, text(command), NOT_ALLOWED, command)


async def there_is_only_one_owner(report: Report) -> None:
    report.step(
        f'In the test database "{database.NAME}", I make a test owner. Your "enclave" is not touched.'
    )
    before = await owners_in_enclave()
    # New tables without a row, so an owner that a test has left behind does not matter
    await database.rebuild()
    async with connected(database.address("db_app_url")) as connection:
        anna = {"email": "anna@example.com", "password_hash": "$argon2id$only-a-test"}
        await connection.execute(insert(Owner).values(anna))
        report.came_out(True, "The first owner is made")
        await must_be_refused(
            report,
            connection,
            insert(Owner).values(anna | {"email": "ben@example.com"}),
            ALREADY_THERE,
            "A second owner",
        )
        await must_be_refused(
            report,
            connection,
            insert(Owner).values(anna | {"password_hash": "hunter2"}),
            AGAINST_A_RULE,
            "A readable password",
        )
        await connection.rollback()
        left = await connection.scalar(select(func.count()).select_from(Owner))
    report.came_out(left == 0, "All of it is undone, no test owner is left")
    after = await owners_in_enclave()
    report.came_out(after == before, f'Owners in your "enclave": {before} before, {after} now')


async def no_start_without_a_secret_file(report: Report) -> None:
    report.step("I start a server with an empty folder instead of your secret files.")
    with tempfile.TemporaryDirectory() as empty:
        try:
            load_settings(Path(empty))
        except SettingsError as error:
            report.came_out(
                "secrets/db_app_url" in str(error), f"The server does not start, and says: {error}"
            )
        else:
            report.came_out(False, "The server starts without its secret file")


async def look_yourself(report: Report) -> None:
    report.step("Now you: look into the database yourself.")
    report.say('docker compose exec postgres psql -U enclave -c "\\d owner"')
    report.say("  The columns, and at the end the two rules: only one owner, only a hashed password.")
    report.say('docker compose exec postgres psql -U enclave -c "\\dp owner"')
    report.say(
        "  Who may do what. enclave_app=arw is the server: add, read, write. There is no d for delete."
    )


FEATURES: dict[str, tuple[str, list[Step]]] = {
    "2": (
        "Database",
        [
            server_is_healthy,
            tables_are_up_to_date,
            server_can_not_change_a_table,
            there_is_only_one_owner,
            no_start_without_a_secret_file,
            look_yourself,
        ],
    ),
}


# Helpers


def ask_the_server() -> str:
    try:
        with urllib.request.urlopen("http://127.0.0.1:8000/api/v1/healthz", timeout=5) as answer:
            return str(load(answer)["status"])
    except HTTPError as answer:
        return str(load(answer)["status"])


def address_of_enclave(secret: str) -> SecretStr:
    return read_secrets(secret)[secret]


async def owners_in_enclave() -> int:
    async with connected(address_of_enclave("db_app_url")) as connection:
        return await connection.scalar(select(func.count()).select_from(Owner)) or 0


@asynccontextmanager
async def connected(address: SecretStr) -> AsyncIterator[AsyncConnection]:
    """One connection. Nothing that is written with it is ever saved."""
    engine = make_engine(address)
    async with engine.connect() as connection:
        yield connection
        await connection.rollback()
    await engine.dispose()


async def must_be_refused(
    report: Report, connection: AsyncConnection, command: Executable, reason: str, words: str
) -> None:
    """Undone in every case, also when the database does it by mistake."""
    point = await connection.begin_nested()
    try:
        await connection.execute(command)
    except DBAPIError as error:
        cause = error.orig.__cause__ if error.orig else None
        report.came_out(
            getattr(cause, "sqlstate", None) == reason, f"{words}: refused, {cause}".splitlines()[0]
        )
    else:
        report.came_out(False, f"{words}: the database did it")
    finally:
        await point.rollback()


async def _all_steps(steps: list[Step]) -> int:
    report = Report()
    for step in steps:
        try:
            await step(report)
        except Exception as error:
            report.came_out(False, f"It broke: {type(error).__name__}: {error}".splitlines()[0])
    if report.wrong:
        print(f"\n{report.wrong} {'thing' if report.wrong == 1 else 'things'} came out wrong.")
    else:
        print("\nEverything came out as it should.")
    return report.wrong


def main(arguments: list[str]) -> int:
    if len(arguments) != 1 or arguments[0] not in FEATURES:
        print("You can try:")
        for number, (name, _) in FEATURES.items():
            print(f"  docker compose exec api python tests/try_it.py {number}   {name}")
        return 1
    name, steps = FEATURES[arguments[0]]
    print(f"Feature {arguments[0]}: {name}")
    return min(asyncio.run(_all_steps(steps)), 1)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
