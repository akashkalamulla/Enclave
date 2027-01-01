"""The audit log: every security event leaves an entry that stays for ever (D37)."""

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, Index, SmallInteger, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from enclave.db import Base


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
