"""What a try to sign in leaves behind, also a good one (D39).

A stranger must not be able to fill the log, because its entries stay for ever. So at most 20 addresses a day
get entries of their own, and all others share one in an hour. The rule itself is in `limits.py`.
"""

from dataclasses import asdict
from datetime import datetime, timedelta
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ColumnElement,
    Index,
    UniqueConstraint,
    func,
    literal_column,
    select,
    text,
    update,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from enclave.auth.limits import Logged, Untold, joint_entry_is_due, share_of_the_log
from enclave.auth.sessions import AuthMethod
from enclave.db import Base
from enclave.events import Actor, Kind, record_event

# One row counts for so long. Every time zone of today differs from world time by whole quarters of an hour.
# So each midnight is a border between two rows, wherever the owner lives
QUARTER = timedelta(minutes=15)


class LoginAttempt(Base):
    """How often the same try came from the same address in one quarter of an hour. With one row for each try,
    a stranger could fill the disk.

    The server can add a row and change its number, nothing else. Old rows go by `delete_old_rows()`.
    """

    __tablename__ = "login_attempt"
    __table_args__ = (
        # Two rows without an address are the same too
        UniqueConstraint(
            "starts_at",
            "ip",
            "method",
            "result",
            "reason",
            name="login_attempt_same_try",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint("tries > 0", name="tries"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    starts_at: Mapped[datetime]
    # Empty: all addresses that have no place in the log
    ip: Mapped[str | None]
    method: Mapped[str]
    result: Mapped[str]
    reason: Mapped[str | None]
    tries: Mapped[int] = mapped_column(server_default="1")


class LoggedIp(Base):
    """What the log has already said about an address. So it does not say the same again and again."""

    __tablename__ = "logged_ip"
    __table_args__ = (
        # Every try asks how many addresses have a place. Also in a flood, only a few rows are in this index
        Index(None, "own_entry_at", postgresql_where=text("own_entry_at IS NOT NULL")),
    )

    ip: Mapped[str] = mapped_column(primary_key=True)
    # Its last entry of its own
    own_entry_at: Mapped[datetime | None]
    # Its last entry about a try while it was blocked
    blocked_entry_at: Mapped[datetime | None]
    # The joint entry after which it was counted last, for the next one
    joint_at: Mapped[datetime | None]
    seen_at: Mapped[datetime]


class JointEntry(Base):
    """Exactly one row: what the next joint entry has to say about addresses without a place in the log."""

    __tablename__ = "joint_entry"
    __table_args__ = (
        Index("joint_entry_only_one", text("(true)"), unique=True),
        CheckConstraint("addresses >= 0 AND tries >= 0", name="counts"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    # Empty: there was none yet
    told_at: Mapped[datetime | None]
    # Since then
    addresses: Mapped[int] = mapped_column(server_default="0")
    tries: Mapped[int] = mapped_column(server_default="0")


# How `login_attempt` calls it. Everything else was refused
_RESULTS = {Kind.ADDRESS_BLOCKED: "blocked", Kind.SETUP_STARTED: "started"}


async def leave_trace(
    session: AsyncSession,
    ip: str,
    kind: Kind,
    *,
    method: AuthMethod,
    reason: StrEnum | None = None,
    always: bool = False,
    **numbers: int | None,
) -> None:
    """Write down what somebody did who is not signed in: in `login_attempt`, and in the log if it may
    get an entry for it.

    `always`: it gets one in any case, because the password was right. `numbers` are details of the entry.
    What is None stays out of it.
    Call it last, like `record_event`. It sends the same commands, whatever the log gets. So the time does not
    tell a stranger that this try has an entry, and the one before had none.
    """
    logged = await _lock_address(session, ip)
    untold, now = await _lock_joint_entry(session)
    # Only after this lock, and in a command of its own. Otherwise two tries could both take the last place
    own_entries = await session.scalars(
        select(LoggedIp.own_entry_at).where(LoggedIp.own_entry_at.is_not(None))
    )
    share = share_of_the_log(
        logged, own_entries, untold, now, always=always, blocked=kind is Kind.ADDRESS_BLOCKED
    )
    await session.execute(update(LoggedIp).where(LoggedIp.ip == ip).values(asdict(share.logged)))
    await session.execute(update(JointEntry).values(asdict(share.untold)))
    counted_for = ip if share.by_itself else None
    await count_attempt(session, counted_for, method, _RESULTS.get(kind, "refused"), reason)
    if share.joint_entry:
        await _tell_together(session, share.joint_entry)
    else:
        details = {"method": method, "reason": reason, **numbers}
        known = {name: value for name, value in details.items() if value is not None}
        await record_event(session, kind, Actor.UNKNOWN, ip, only_if=share.own_entry, **known)


async def write_joint_entry(sessions: async_sessionmaker[AsyncSession]) -> None:
    """For the worker. When no further try comes, no request tells the rest."""
    async with sessions.begin() as session:
        untold, now = await _lock_joint_entry(session)
        if joint_entry_is_due(untold, now):
            await session.execute(update(JointEntry).values(asdict(Untold(told_at=now))))
            await _tell_together(session, untold)


async def _lock_address(session: AsyncSession, ip: str) -> Logged:
    """One command, also for a new address."""
    added = insert(LoggedIp).values(ip=ip, seen_at=func.now())
    seen = added.on_conflict_do_update(index_elements=[LoggedIp.ip], set_={"seen_at": func.now()})
    said = (LoggedIp.own_entry_at, LoggedIp.blocked_entry_at, LoggedIp.joint_at)
    return Logged(*(await session.execute(seen.returning(*said))).one())


async def _lock_joint_entry(session: AsyncSession) -> tuple[Untold, datetime]:
    """And what time it is. Until the end of this request, nobody else decides what the log gets."""
    row = select(JointEntry.told_at, JointEntry.addresses, JointEntry.tries, func.clock_timestamp())
    told_at, addresses, tries, now = (await session.execute(row.with_for_update())).one()
    return Untold(told_at, addresses, tries), now


async def _tell_together(session: AsyncSession, untold: Untold) -> None:
    await record_event(
        session,
        Kind.MANY_ADDRESSES,
        Actor.UNKNOWN,
        None,
        addresses=untold.addresses,
        tries=untold.tries,
    )


async def count_attempt(
    session: AsyncSession, ip: str | None, method: AuthMethod, result: str, reason: StrEnum | None
) -> None:
    """One more try of this kind. Without an address, it goes into the row of all that have no place."""
    added = insert(LoginAttempt).values(
        starts_at=quarter_of(func.now()), ip=ip, method=method, result=result, reason=reason
    )
    await session.execute(
        added.on_conflict_do_update(
            constraint="login_attempt_same_try", set_={"tries": LoginAttempt.tries + 1}
        )
    )


def quarter_of(moment: ColumnElement[datetime]) -> ColumnElement[datetime]:
    """When the quarter of an hour began in which this moment lies."""
    return func.date_bin(QUARTER, moment, literal_column("timestamptz 'epoch'"))
