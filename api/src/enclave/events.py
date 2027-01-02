"""The audit log: every security event leaves an entry that stays for ever (D37).

Some entries are also an alert. Both are saved together, so no alert gets lost (D38).
"""

from dataclasses import asdict
from datetime import datetime
from enum import StrEnum, auto
from typing import Any, Self
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Index,
    Select,
    SmallInteger,
    exists,
    func,
    insert,
    literal,
    or_,
    select,
    text,
    true,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from enclave.alert_tables import Alert, AlertChannel, AlertDelivery, AlertRule, Switch, Tell
from enclave.chain import Entry, Link, next_entry
from enclave.db import Base
from enclave.ip import counted_ip
from enclave.news import News, keep
from enclave.owner import Owner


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
    """Who did it. UNKNOWN is everybody who is not signed in, also the owner with a typing mistake.
    SYSTEM is Enclave itself."""

    OWNER = auto()
    UNKNOWN = auto()
    SYSTEM = auto()


class Kind(StrEnum):
    """What can happen. Its group, its result and its alert belong to it, so no caller can mix them up."""

    group: Group
    result: Result
    # Does the owner get an alert about it? Always, never, or as this switch stands
    alert: Switch | Tell

    def __new__(cls, word: str, group: Group, result: Result, alert: Switch | Tell) -> Self:
        kind = str.__new__(cls, word)
        kind._value_ = word
        kind.group = group
        kind.result = result
        kind.alert = alert
        return kind

    SETUP_STARTED = "setup_started", Group.KEYS_SETTINGS, Result.OK, Tell.NEVER
    AUTHENTICATOR_ADDED = "authenticator_added", Group.KEYS_SETTINGS, Result.OK, Tell.ALWAYS
    PASSWORD_CHANGED = "password_changed", Group.KEYS_SETTINGS, Result.OK, Tell.ALWAYS
    SIGNED_IN = "signed_in", Group.SIGN_INS, Result.ALLOWED, Switch.SIGN_IN
    RECOVERY_CODE_USED = "recovery_code_used", Group.SIGN_INS, Result.ALLOWED, Tell.ALWAYS
    SIGN_IN_REFUSED = "sign_in_refused", Group.SIGN_INS, Result.FAILED, Switch.SIGN_IN_FAILED
    TRIPWIRE_FIRED = "tripwire_fired", Group.SIGN_INS, Result.BLOCKED, Tell.ALWAYS
    # Too many wrong codes with the right password. Now codes from the app are refused, also the right ones
    APP_CODES_CLOSED = "app_codes_closed", Group.SIGN_INS, Result.BLOCKED, Tell.ALWAYS
    ADDRESS_LOCKED = "address_locked", Group.SIGN_INS, Result.BLOCKED, Switch.SIGN_IN_FAILED
    # It has tried again, although it is locked
    ADDRESS_BLOCKED = "address_blocked", Group.SIGN_INS, Result.BLOCKED, Switch.SIGN_IN_FAILED
    # One entry for all addresses that have no place of their own in the log
    MANY_ADDRESSES = "many_addresses", Group.SIGN_INS, Result.FAILED, Switch.SIGN_IN_FAILED
    SIGNED_OUT = "signed_out", Group.SIGN_INS, Result.OK, Tell.NEVER
    TEST_ALERT = "test_alert", Group.KEYS_SETTINGS, Result.OK, Tell.ALWAYS
    JOB_FAILED = "job_failed", Group.KEYS_SETTINGS, Result.FAILED, Tell.ALWAYS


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
    # Empty until feature 8. It belongs to the hash already now
    device: Mapped[str | None]
    # Where the request came from. Empty: nobody asked for it, or the entry is from before feature 6
    ip: Mapped[str | None]
    # Empty until somebody checks the country (D39)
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
    session: AsyncSession,
    kind: Kind,
    actor: Actor,
    ip: str | None,
    *,
    only_if: bool = True,
    **details: StrEnum | int | bool | UUID,
) -> None:
    """Write one entry, and its alert. They are saved together with what the request did, or not at all.

    Call it last: until the request is saved, everybody else who wants to write an entry waits. And a request
    that then asks for another row could wait for somebody who waits for this one.
    `ip` is where the request came from, in the form of `enclave.ip`. None: nobody asked for it.
    Without `only_if` it writes nothing, but with the same commands. So the time tells nobody about it.
    Any other plain text is refused, because it could be a file name, an email address or a password.
    """
    if ip is not None and counted_ip(ip) != ip:
        raise TypeError("Only an address in the form that counts may get into the audit log: ip")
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
        ip=ip,
        details=before.details,
    )
    is_alert = (await session.execute(_add(entry, kind.alert, only_if=only_if))).scalar_one()
    await session.execute(update(AuditHead).where(literal(only_if)).values(seq=entry.seq, hash=entry.hash))
    if only_if:
        keep(session, News(entry.seq, kind, is_alert))


def _add(entry: Entry, alert: Switch | Tell, *, only_if: bool) -> Select[bool]:
    """Add the entry, its alert, and one delivery for each channel that is on. The answer: is it an alert?

    One command, and for every kind the same words: only the values are different. So the time it takes
    tells nobody that the tripwire has just fired.
    """
    columns = AuditEvent.__table__.c
    values = {name: literal(value, columns[name].type) for name, value in asdict(entry).items()}
    row = select(*values.values()).where(literal(only_if))
    added = insert(AuditEvent).from_select(list(values), row).returning(AuditEvent.seq).cte("added")
    # Until the setup is finished, everybody can type an address there, and nobody may get an email
    setup_is_finished = exists().where(Owner.setup_finished_at.is_not(None))
    # No switch has the name "always" or "never", so for these two nothing is found
    switched_on = exists().where(AlertRule.name == alert, AlertRule.enabled)
    wanted = or_(literal(alert is Tell.ALWAYS), switched_on)
    told = (
        insert(Alert)
        .from_select(["audit_seq"], select(added.c.seq).where(setup_is_finished, wanted))
        .returning(Alert.audit_seq)
        .cte("told")
    )
    ways = (
        select(told.c.audit_seq, AlertChannel.id)
        .select_from(told)
        .join(AlertChannel, true())
        .where(AlertChannel.enabled)
    )
    sent = insert(AlertDelivery).from_select(["audit_seq", "channel_id"], ways).cte("sent")
    return select(exists(select(told.c.audit_seq))).add_cte(sent)


def _refuse_private(name: str, value: object) -> None:
    # Not `str`: a StrEnum is one too, but its words stand in our code
    if not isinstance(value, StrEnum | int | UUID):
        # Never with the value: this text may get into another log
        raise TypeError(f"No {type(value).__name__} may get into the audit log: {name}")
