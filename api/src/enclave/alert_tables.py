"""The tables of the alerts: what must be told, the ways to the owner, and what has already gone out (D38).

They stand here and not in `enclave.alerts`: `enclave.events` writes them, and `enclave.alerts` reads the log.
In one place, the two would need each other.
"""

from datetime import datetime
from enum import StrEnum, auto
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, func, text
from sqlalchemy.orm import Mapped, mapped_column

from enclave.db import Base


class Tell(StrEnum):
    """For a kind of entry without a switch."""

    ALWAYS = auto()
    NEVER = auto()


class Switch(StrEnum):
    """The switches under "Alert me when" on the page Security. Each one is a row in `alert_rule`."""

    SIGN_IN = auto()
    SIGN_IN_FAILED = auto()


class ChannelKind(StrEnum):
    EMAIL = auto()


class Alert(Base):
    """An entry of the log that the owner must hear about.

    It has no key to `audit_event`. Nothing ever deletes an entry, so a key would protect nothing.
    But with it, the database would refuse some attacks on the log before the guard of the log sees them.
    """

    __tablename__ = "alert"

    audit_seq: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)


class AlertChannel(Base):
    """A way to the owner. For now only the email. Its address is the one in `owner`."""

    __tablename__ = "alert_channel"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    kind: Mapped[str] = mapped_column(unique=True)
    enabled: Mapped[bool]
    # The first delivery. Empty: nobody knows yet if this way works
    verified_at: Mapped[datetime | None]


class AlertRule(Base):
    """How a switch stands."""

    __tablename__ = "alert_rule"

    name: Mapped[str] = mapped_column(primary_key=True)
    enabled: Mapped[bool]


class AlertDelivery(Base):
    """An alert on its way through one channel."""

    __tablename__ = "alert_delivery"
    __table_args__ = (
        CheckConstraint("attempts >= 0", name="attempts"),
        CheckConstraint("num_nonnulls(delivered_at, sent_as, latency_ms) IN (0, 3)", name="delivered"),
        # The worker looks for these every few seconds, and the table grows as long as the log
        Index("alert_delivery_waiting", "audit_seq", postgresql_where=text("delivered_at IS NULL")),
        Index(None, "delivered_at"),
    )

    audit_seq: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(Alert.audit_seq), primary_key=True, autoincrement=False
    )
    channel_id: Mapped[UUID] = mapped_column(ForeignKey(AlertChannel.id), primary_key=True)
    # So often an email with this alert was tried
    attempts: Mapped[int] = mapped_column(server_default="0")
    next_try_at: Mapped[datetime | None]
    delivered_at: Mapped[datetime | None]
    # The smallest number in the same email. So feature 17 can count emails, and not only entries
    sent_as: Mapped[int | None] = mapped_column(BigInteger)
    # From the moment when the email was allowed to go out. In an int, 25 days would be too many
    latency_ms: Mapped[int | None] = mapped_column(BigInteger)
