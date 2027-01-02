"""The page Activity: read the audit log, and check that nobody has changed it."""

from datetime import UTC, datetime
from typing import Annotated, Any, Literal, NamedTuple

from fastapi import APIRouter, Query
from pydantic import AwareDatetime, BaseModel, BeforeValidator, ConfigDict, Field
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from enclave.alert_tables import AlertDelivery
from enclave.auth.fields import Input, TypedIp
from enclave.auth.parts import ServerParts
from enclave.auth.sessions import SignedIn
from enclave.chain import START, Entry, first_broken
from enclave.db import DbSession
from enclave.errors import may_answer
from enclave.events import AuditEvent, AuditHead, Group, Kind, Result

# The check reads so many entries at once. The server answers nobody else while it calculates their hashes,
# and for this many that is about 15 ms
PART = 1000

# The rows without the class around them, because an `Entry` needs only the values
_ENTRIES = select(*AuditEvent.__table__.columns)
# It stands next to the log and not in it, because an entry never changes
_ALERT = (
    select(case((func.count(AlertDelivery.delivered_at) > 0, "sent"), (func.count() > 0, "waiting")))
    .where(AlertDelivery.audit_seq == AuditEvent.seq)
    .scalar_subquery()
    .label("alert")
)

router = APIRouter()


# The check


class Checked(NamedTuple):
    """So many entries are good. If there is a `first_break`, the chain does not fit from that number on."""

    good: int
    first_break: int | None


async def check_log(sessions: async_sessionmaker[AsyncSession]) -> Checked:
    """Walk through the whole log, from the first entry to the one that is the newest right now.

    Each part has its own short connection. So nobody waits for the check, and what arrives
    in the meantime is not part of it.
    """
    async with sessions() as session:
        last_entry = select(func.max(AuditEvent.seq)).scalar_subquery()
        # Both in one command. Otherwise an entry could arrive just between them
        found = await session.execute(select(AuditHead.seq, AuditHead.hash, last_entry.label("last_entry")))
        newest = found.one_or_none()
    if newest is None:
        return _broken_at(1)
    place = START
    while place.seq < newest.seq:
        async with sessions() as session:
            found = await session.execute(
                _ENTRIES.where(AuditEvent.seq > place.seq, AuditEvent.seq <= newest.seq)
                .order_by(AuditEvent.seq)
                .limit(PART)
            )
            part = [Entry(**row) for row in found.mappings()]
        # No entry at all: the next one is missing, and everything after it too
        broken = first_broken(part, place) if part else place.seq + 1
        if broken is not None:
            return _broken_at(broken)
        place = part[-1].link
    if place != (newest.seq, newest.hash):
        # The last entry is good in itself, but it is another one than the newest. No entry has the number 0
        return _broken_at(max(newest.seq, 1))
    if newest.last_entry and newest.last_entry > newest.seq:
        # There are more entries than there should be: somebody has set the newest number back
        return _broken_at(newest.seq + 1)
    return Checked(newest.seq, None)


def _broken_at(number: int) -> Checked:
    return Checked(number - 1, number)


class VerifyBody(BaseModel):
    """`checked`: so many entries are good. `first_break_seq`: from this number on, the chain does not fit."""

    ok: bool
    checked: int
    first_break_seq: int | None


@router.post("/audit/verify", responses=may_answer(401, 403))
async def verify(visitor: SignedIn, parts: ServerParts) -> VerifyBody:
    """Calculate every hash again. Changed or missing entries are found, also when the newest are missing."""
    good, first_break = await check_log(parts.sessions)
    return VerifyBody(ok=first_break is None, checked=good, first_break_seq=first_break)


# The pages


class Wanted(Input):
    """Which entries the page wants to show."""

    # The largest number that the database knows
    before: int | None = Field(None, ge=1, lt=2**63)
    limit: int = Field(50, ge=1, le=100)
    group: Group | Literal["blocked"] | None = None
    # With a limit on both sides: at the very ends of the calendar, there is no time in UTC any more
    since: AwareDatetime | None = Field(
        None, ge=datetime(1970, 1, 1, tzinfo=UTC), lt=datetime(9999, 1, 1, tzinfo=UTC)
    )
    ip: TypedIp | None = None


class EntryBody(BaseModel):
    """The words are plain texts here. Somebody who changed the log can write anything into it,
    and with most of it the page still opens. Not with all of it: an impossible time, for example,
    gives an error 500. See the known limits in docs/features/04-audit-log.md.

    `alert`: how far the message to the owner about this entry is. Empty: there is none.
    """

    model_config = ConfigDict(from_attributes=True)

    seq: int
    at: datetime
    kind: str
    actor: str
    result: str
    device: str | None
    ip: str | None
    country: str | None
    details: Any
    hash: Annotated[str, BeforeValidator(bytes.hex)]
    alert: Literal["waiting", "sent"] | None


class LogBody(BaseModel):
    """`next_before`: send it as `before` for older entries. `total`: so many are in the whole log."""

    entries: list[EntryBody]
    next_before: int | None
    total: int


@router.get("/audit", responses=may_answer(401, 403, 422))
async def read_log(visitor: SignedIn, session: DbSession, wanted: Annotated[Wanted, Query()]) -> LogBody:
    """The entries of the audit log, the newest first."""
    entries = _ENTRIES.add_columns(_ALERT).order_by(AuditEvent.seq.desc()).limit(wanted.limit + 1)
    if wanted.before:
        entries = entries.where(AuditEvent.seq < wanted.before)
    if wanted.since:
        entries = entries.where(AuditEvent.at >= wanted.since)
    if wanted.ip:
        entries = entries.where(AuditEvent.ip == wanted.ip)
    if wanted.group == "blocked":
        entries = entries.where(AuditEvent.result == Result.BLOCKED)
    elif wanted.group:
        entries = entries.where(AuditEvent.kind.in_([kind for kind in Kind if kind.group is wanted.group]))
    found = (await session.execute(entries)).all()
    shown = found[: wanted.limit]
    return LogBody(
        entries=[EntryBody.model_validate(one) for one in shown],
        # One more than the page shows: so there is a next page
        next_before=shown[-1].seq if len(found) > len(shown) else None,
        total=await session.scalar(select(AuditHead.seq)) or 0,
    )
