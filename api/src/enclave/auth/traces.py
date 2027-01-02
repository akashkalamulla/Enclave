"""What a try to sign in leaves behind, also a good one (D39)."""

from datetime import datetime, timedelta
from enum import StrEnum
from uuid import UUID

from sqlalchemy import CheckConstraint, ColumnElement, Index, UniqueConstraint, func, literal_column, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from enclave.auth.sessions import AuthMethod
from enclave.db import Base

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
    # When the joint entry has counted this address last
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
