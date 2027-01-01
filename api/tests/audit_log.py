"""What the tests need to look at the audit log."""

from helpers import Sql
from sqlalchemy import event
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncEngine

from enclave.chain import START, Entry, first_broken


async def whole_log(sql: Sql) -> list[Entry]:
    """Every entry, the oldest first. Each look also checks the chain and the place of the newest entry."""
    entries = [Entry(**row._mapping) for row in await sql("SELECT * FROM audit_event ORDER BY seq")]
    assert first_broken(entries, START) is None
    assert await sql("SELECT seq, hash FROM audit_head") == [entries[-1].link if entries else START]
    return entries


def commands_after_the_log(engine: AsyncEngine) -> list[str]:
    """Grows when a transaction goes on with something else after it has locked the log.

    The log must always come last (D37). Otherwise two requests could wait for each other for ever,
    and everybody else would wait longer than needed.
    """
    late: list[str] = []

    def command(connection: Connection, cursor: object, words: str, *more: object) -> None:
        if "audit_head" in words or "audit_event" in words:
            connection.info["has_the_log"] = connection.info.get("has_the_log") or "FOR UPDATE" in words
        elif connection.info.get("has_the_log"):
            late.append(words)

    def over(connection: Connection) -> None:
        connection.info.pop("has_the_log", None)

    event.listen(engine.sync_engine, "before_cursor_execute", command)
    event.listen(engine.sync_engine, "commit", over)
    event.listen(engine.sync_engine, "rollback", over)
    return late
