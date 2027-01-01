"""What the tests need to look at the audit log."""

from collections.abc import Iterable
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from itertools import cycle

from helpers import Sql
from sqlalchemy import event, insert, update
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncEngine

from enclave.chain import START, Entry, first_broken, next_entry
from enclave.events import Actor, AuditEvent, AuditHead, Kind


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


async def fill(migrator: AsyncEngine, count: int) -> list[Entry]:
    """Put this many good entries into an empty log, one each minute, and all kinds in turn."""
    first = datetime(2027, 1, 1, tzinfo=UTC)
    minutes = (first + timedelta(minutes=number) for number in range(count))
    return await write(migrator, zip(minutes, cycle(Kind), strict=False))


async def write(migrator: AsyncEngine, happened: Iterable[tuple[datetime, Kind]]) -> list[Entry]:
    """Put good entries into an empty log: when each one happened, and what. The oldest first."""
    log: list[Entry] = []
    for number, (at, kind) in enumerate(happened):
        log.append(
            next_entry(
                log[-1].link if log else START,
                at=at,
                kind=kind,
                actor=Actor.OWNER,
                result=kind.result,
                details={"number": number},
            )
        )
    async with migrator.begin() as connection:
        await connection.execute(insert(AuditEvent), [asdict(entry) for entry in log])
        await connection.execute(update(AuditHead).values(seq=log[-1].seq, hash=log[-1].hash))
    return log
