"""What the page asks about the alerts (D38): the bell, the ways to the owner, the switches, the test."""

from datetime import datetime, timedelta
from math import ceil

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select, true, update
from sqlalchemy.ext.asyncio import AsyncSession

from enclave.alert_tables import Alert, AlertChannel, AlertDelivery, AlertRule, Switch
from enclave.auth.fields import Input
from enclave.auth.sessions import SignedIn
from enclave.db import DbSession
from enclave.errors import Denied, may_answer
from enclave.events import Actor, AuditEvent, AuditHead, Kind, record_event
from enclave.owner import Owner
from enclave.waits import is_ahead

# A test alert leaves an entry that stays for ever. So in this time, at most so many
MOST_TESTS = {timedelta(minutes=1): 1, timedelta(days=1): 10}

router = APIRouter()


# The bell


class UnseenBody(BaseModel):
    """`newest` is the number of the newest alert. Send it as `up_to` when the owner has seen them all."""

    count: int
    newest: int | None


@router.get("/alerts/unseen", responses=may_answer(401, 403))
async def count_unseen(visitor: SignedIn, session: DbSession) -> UnseenBody:
    """The alerts that the owner has not seen yet."""
    seen = select(Owner.alerts_seen_up_to).scalar_subquery()
    unseen = select(func.count()).select_from(Alert).where(Alert.audit_seq > seen).scalar_subquery()
    newest = select(func.max(Alert.audit_seq)).scalar_subquery()
    found = (await session.execute(select(unseen.label("unseen"), newest.label("newest")))).one()
    return UnseenBody(count=found.unseen, newest=found.newest)


class Seen(Input):
    up_to: int = Field(ge=0, lt=2**63)


@router.put("/alerts/seen", status_code=204, responses=may_answer(401, 403, 413, 422))
async def note_seen(seen: Seen, visitor: SignedIn, session: DbSession) -> None:
    """The owner has seen all alerts up to this number, on every device. It never goes back."""
    # Not past the newest entry. Otherwise somebody could hide the alerts that are still to come
    newest_entry = select(AuditHead.seq).scalar_subquery()
    up_to = func.least(seen.up_to, newest_entry)
    await session.execute(
        update(Owner).values(alerts_seen_up_to=func.greatest(Owner.alerts_seen_up_to, up_to))
    )


# The ways to the owner, and the switches


class ChannelBody(BaseModel):
    """`waiting`: so many alerts have not gone out yet. `verified_at`: when the first one did."""

    kind: str
    address: str
    enabled: bool
    verified_at: datetime | None
    waiting: int
    last_sent_at: datetime | None


class ChannelsBody(BaseModel):
    channels: list[ChannelBody]


@router.get("/alerts/channels", responses=may_answer(401, 403))
async def list_channels(visitor: SignedIn, session: DbSession) -> ChannelsBody:
    """The ways on which alerts go to the owner."""
    its_own = AlertDelivery.channel_id == AlertChannel.id
    waiting = select(func.count()).where(its_own, AlertDelivery.delivered_at.is_(None)).scalar_subquery()
    last_sent = select(func.max(AlertDelivery.delivered_at)).where(its_own).scalar_subquery()
    found = await session.execute(
        select(
            AlertChannel.kind,
            # Until feature 8, the email is the only one
            Owner.email.label("address"),
            AlertChannel.enabled,
            AlertChannel.verified_at,
            waiting.label("waiting"),
            last_sent.label("last_sent_at"),
        )
        .join(Owner, true())
        .order_by(AlertChannel.kind)
    )
    return ChannelsBody(channels=[ChannelBody(**one) for one in found.mappings()])


class RuleBody(BaseModel):
    name: Switch
    enabled: bool


class RulesBody(BaseModel):
    rules: list[RuleBody]


@router.get("/alerts/rules", responses=may_answer(401, 403))
async def list_rules(visitor: SignedIn, session: DbSession) -> RulesBody:
    """How the switches under "Alert me when" stand."""
    on = set(await session.scalars(select(AlertRule.name).where(AlertRule.enabled)))
    return RulesBody(rules=[RuleBody(name=switch, enabled=switch in on) for switch in Switch])


# The test alert


@router.post("/alerts/test", status_code=202, response_class=Response, responses=may_answer(401, 403, 429))
async def send_test(visitor: SignedIn, session: DbSession) -> None:
    """A test alert goes the same way as a real one. This answer does not wait for it."""
    # Two requests at the same moment: the second one waits here, and then it sees the entry of the first
    await session.execute(select(Owner.id).with_for_update())
    wait = await _wait_for_next_test(session)
    if wait:
        raise Denied(429, "too_many_tests", {"Retry-After": str(ceil(wait.total_seconds()))})
    await record_event(session, Kind.TEST_ALERT, Actor.OWNER, visitor.ip)


async def _wait_for_next_test(session: AsyncSession) -> timedelta:
    # Not now(): that is when this request began, and since then it may have waited for another one
    now = (await session.execute(select(func.clock_timestamp()))).scalar_one()
    last = select(AuditEvent.at).where(AuditEvent.kind == Kind.TEST_ALERT).order_by(AuditEvent.seq.desc())
    newest_first = (await session.scalars(last.limit(max(MOST_TESTS.values())))).all()
    waits = [
        newest_first[most - 1] + time - now
        for time, most in MOST_TESTS.items()
        if len(newest_first) >= most and is_ahead(newest_first[most - 1] + time, time, now)
    ]
    return max(waits, default=timedelta(0))
