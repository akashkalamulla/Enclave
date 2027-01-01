"""The audit log: every security event leaves an entry that stays for ever (D37)."""

from dataclasses import asdict
from datetime import datetime
from enum import StrEnum, auto
from typing import Any, Self
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Index,
    SmallInteger,
    func,
    insert,
    literal,
    select,
    text,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from enclave.chain import Link, next_entry
from enclave.db import Base


class Group(StrEnum):
    """The tabs of the page Activity. The tab "blocked" is not here: it shows a result, from every group."""

    SIGN_INS = auto()
    KEYS_SETTINGS = auto()


class Result(StrEnum):
    OK = auto()
    ALLOWED = auto()
    FAILED = auto()
    BLOCKED = auto()


class Actor(StrEnum):
    """Who did it. UNKNOWN is everybody who is not signed in, also the owner with a typing mistake."""

    OWNER = auto()
    UNKNOWN = auto()


class Kind(StrEnum):
    """What can happen. The group and the result belong to the kind, so no caller can mix them up."""

    group: Group
    result: Result

    def __new__(cls, word: str, group: Group, result: Result) -> Self:
        kind = str.__new__(cls, word)
        kind._value_ = word
        kind.group = group
        kind.result = result
        return kind

    SETUP_STARTED = "setup_started", Group.KEYS_SETTINGS, Result.OK
    AUTHENTICATOR_ADDED = "authenticator_added", Group.KEYS_SETTINGS, Result.OK
    PASSWORD_CHANGED = "password_changed", Group.KEYS_SETTINGS, Result.OK
    SIGNED_IN = "signed_in", Group.SIGN_INS, Result.ALLOWED
    RECOVERY_CODE_USED = "recovery_code_used", Group.SIGN_INS, Result.ALLOWED
    SIGN_IN_REFUSED = "sign_in_refused", Group.SIGN_INS, Result.FAILED
    TRIPWIRE_FIRED = "tripwire_fired", Group.SIGN_INS, Result.BLOCKED
    SIGNED_OUT = "signed_out", Group.SIGN_INS, Result.OK


class AuditEvent(Base):
    """One entry. What the columns mean for the chain is in `enclave.chain.Entry`.

    The server can read and add. A guard in the database refuses every change, for every role.
    """

    __tablename__ = "audit_event"
    __table_args__ = (
        CheckConstraint("seq > 0", name="from_one"),
        CheckConstraint("octet_length(prev_hash) = 32 AND octet_length(hash) = 32", name="hashes"),
    )

    # Not counted by the database: its own counter skips a number when a request is undone
    seq: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    format: Mapped[int] = mapped_column(SmallInteger)
    at: Mapped[datetime]
    kind: Mapped[str]
    actor: Mapped[str]
    result: Mapped[str]
    # Empty until feature 8 and feature 6. They belong to the hash already now
    device: Mapped[str | None]
    ip: Mapped[str | None]
    country: Mapped[str | None]
    details: Mapped[dict[str, Any]] = mapped_column(JSONB)
    prev_hash: Mapped[bytes]
    hash: Mapped[bytes]


class AuditHead(Base):
    """Exactly one row: the number and the hash of the newest entry. Before the first: 0 and 32 zero bytes.

    The chain alone does not notice when its last entries are missing. And who wants to write an entry
    locks this row first, so two requests never take the same number.
    """

    __tablename__ = "audit_head"
    __table_args__ = (
        Index("audit_head_only_one", text("(true)"), unique=True),
        CheckConstraint("octet_length(hash) = 32", name="hash"),
    )

    seq: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    hash: Mapped[bytes]


async def record_event(
    session: AsyncSession, kind: Kind, actor: Actor, **details: StrEnum | int | bool | UUID
) -> None:
    """Write one entry. It is saved together with what the request did, or not at all.

    Call it last: until the request is saved, everybody else who wants to write an entry waits. And a request
    that then asks for another row could wait for somebody who waits for this one.
    A plain text is refused, because it could be a file name, an email address or a password.
    """
    for name, value in {"actor": actor, **details}.items():
        _refuse_private(name, value)
    plain = {name: str(value) if isinstance(value, UUID) else value for name, value in details.items()}
    # Takes the lock. And it brings back the time and the details as the database keeps them, because
    # the hash must still fit when somebody reads them later
    before = (
        await session.execute(
            select(
                AuditHead.seq,
                AuditHead.hash,
                func.clock_timestamp().label("at"),
                literal(plain, JSONB).label("details"),
            ).with_for_update()
        )
    ).one()
    entry = next_entry(
        Link(before.seq, before.hash),
        at=before.at,
        kind=kind,
        actor=actor,
        result=kind.result,
        details=before.details,
    )
    await session.execute(insert(AuditEvent).values(asdict(entry)))
    await session.execute(update(AuditHead).values(seq=entry.seq, hash=entry.hash))


def _refuse_private(name: str, value: object) -> None:
    # Not `str`: a StrEnum is one too, but its words stand in our code
    if not isinstance(value, StrEnum | int | UUID):
        # Never with the value: this text may get into another log
        raise TypeError(f"No {type(value).__name__} may get into the audit log: {name}")
