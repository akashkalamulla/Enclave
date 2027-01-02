"""Sends the alerts that wait in the database. Whatever breaks, they wait there for the next try (D38)."""

import asyncio
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, NamedTuple
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy import ARRAY, BigInteger, Row, any_, case, exists, func, literal, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.sql.dml import Update

from enclave.alert_tables import AlertChannel, AlertDelivery, ChannelKind
from enclave.alerts.due import PAUSE, WAITS, Due, Waiting, due_letters
from enclave.alerts.letters import (
    COLLECTED_KINDS,
    ONLY_THE_CODE_WAS_WRONG,
    Collected,
    Moment,
    Told,
    collected_as,
    write_letter,
)
from enclave.alerts.mail import MailFailed, MailServer
from enclave.auth.limits import codes_closed_until
from enclave.errors import log_bug
from enclave.events import AuditEvent, Kind
from enclave.jobs import TimedJob
from enclave.owner import Owner
from enclave.waits import wait_after

# For a whole run. It must be over before the first email of this run is due again
RUN_SECONDS = 45
MOST_EMAILS = 20
# So many alerts are read at once. Only what strangers do without the password can ever be more
MOST_WAITING = 10_000

_log = structlog.get_logger()

_EMAIL = select(AlertChannel.id).where(AlertChannel.kind == ChannelKind.EMAIL).scalar_subquery()
# Also when somebody has switched the channel off since then: what was saved for it goes out
_NOT_DELIVERED = (AlertDelivery.channel_id == _EMAIL, AlertDelivery.delivered_at.is_(None))
# What an email needs from an entry. Without the rest, a run with 10,000 entries is much faster
_TOLD = (AuditEvent.seq, AuditEvent.kind, AuditEvent.at, AuditEvent.ip, AuditEvent.details)


@dataclass(frozen=True)
class SendingParts:
    """What the sending needs."""

    sessions: async_sessionmaker[AsyncSession]
    mail: MailServer
    # The times in the emails are in this one
    zone: ZoneInfo
    clock: Callable[[], datetime]


class Sent(NamedTuple):
    """How many emails of this run got out, and how many did not."""

    delivered: int
    failed: int


async def deliver_alerts(parts: SendingParts) -> Sent:
    """Send what is due now. Any number of runs may work at the same time, each one with its own emails.

    An error of the database ends the run and gets out. Everything else goes only into the log:
    the email is tried again later, and the others still go out.
    """
    chosen = await _take(parts)
    if not chosen:
        return Sent(delivered=0, failed=0)
    delivered = 0
    end = asyncio.get_running_loop().time() + RUN_SECONDS
    async with parts.mail.line() as line:
        for due in chosen:
            address, moment = await _look(due, parts)
            try:
                async with asyncio.timeout_at(end):
                    await line.send(write_letter(due.told, moment, parts.zone), address)
            except MailFailed as failed:
                _log.warning("email_failed", kind=failed.kind, status=failed.status)
                if failed.unreachable:
                    break
            except TimeoutError:
                _log.warning("email_failed", kind="TimeoutError")
                break
            except Exception as bug:
                log_bug("email_failed", bug)
            else:
                await _note(due, parts)
                delivered += 1
    return Sent(delivered, failed=len(chosen) - delivered)


async def most_tries(session: AsyncSession) -> int:
    """Of all alerts that still wait: how often was the email tried that was tried most often?"""
    return await session.scalar(select(func.max(AlertDelivery.attempts)).where(*_NOT_DELIVERED)) or 0


async def _take(parts: SendingParts) -> list[Due]:
    """Choose the emails of this run, and write down when each one is due again.

    That comes before the sending. So no other run takes them too, and when somebody kills this one,
    they come again by themselves.
    """
    async with parts.sessions.begin() as session:
        # Mostly nothing waits. Then it ends here, and the database has nothing to write down
        if not await session.scalar(select(exists().where(*_NOT_DELIVERED))):
            return []
        # Of two runs, the second one waits here, and then sees what the first one has taken. A sign-in does
        # not wait: its new alert points to this row, and only a plain FOR UPDATE would hold that up
        await session.execute(
            select(AlertChannel.id).where(AlertChannel.id == _EMAIL).with_for_update(key_share=True)
        )
        now = parts.clock()
        waiting = await _waiting(session)
        chosen = due_letters(waiting, await _delivered(session, waiting, now), now)[:MOST_EMAILS]
        for due in chosen:
            next_try_at = now + wait_after(due.attempts + 1, WAITS)
            await session.execute(
                _rows_of(due).values(attempts=AlertDelivery.attempts + 1, next_try_at=next_try_at)
            )
    return chosen


async def _look(due: Due, parts: SendingParts) -> tuple[str, Moment]:
    """The address, and how things are right now. Just before each email, because the advice depends on it."""
    newest = due.told[-1]
    changed_since = exists().where(AuditEvent.kind == Kind.PASSWORD_CHANGED, AuditEvent.seq > newest.seq)
    works_again = exists().where(TimedJob.name == newest.word("job"), TimedJob.failures == 0)
    async with parts.sessions() as session:
        found = await session.execute(
            select(
                Owner.email, Owner.must_change_password, Owner.wrong_code_times, changed_since, works_again
            )
        )
        address, must_change, wrong_code_times, changed, works = found.one()
    return address, Moment(
        must_change,
        password_changed_since=changed,
        job_works_again=works,
        app_codes_closed_until=codes_closed_until(wrong_code_times, parts.clock()),
    )


async def _note(due: Due, parts: SendingParts) -> None:
    """The mail server has it. From now on nobody sends it again."""
    now = parts.clock()
    async with parts.sessions.begin() as session:
        # First the channel and then the rows, like in `_take`. Otherwise two runs could wait for each other
        await session.execute(
            update(AlertChannel)
            .where(AlertChannel.id == _EMAIL, AlertChannel.verified_at.is_(None))
            .values(verified_at=now)
        )
        late = max(timedelta(), now - due.since)
        await session.execute(
            _rows_of(due).values(
                delivered_at=now, sent_as=due.told[0].seq, latency_ms=late // timedelta(milliseconds=1)
            )
        )


async def _waiting(session: AsyncSession) -> list[Waiting]:
    """Each alert without an email, and of each group the oldest first."""
    without_the_password_last = case(
        (AuditEvent.kind.not_in(COLLECTED_KINDS), 1),
        (AuditEvent.details["reason"].astext.in_(ONLY_THE_CODE_WAS_WRONG), 2),
        else_=3,
    )
    found = await session.execute(
        select(*_TOLD, AlertDelivery.attempts, AlertDelivery.next_try_at)
        .join(AlertDelivery, AlertDelivery.audit_seq == AuditEvent.seq)
        .where(*_NOT_DELIVERED)
        .order_by(without_the_password_last, AuditEvent.seq)
        .limit(MOST_WAITING)
    )
    return [Waiting(_told(row), row.attempts, row.next_try_at) for row in found]


async def _delivered(
    session: AsyncSession, waiting: Sequence[Waiting], now: datetime
) -> Mapping[Collected, list[datetime]]:
    """When the emails about each group of tries went out. Only those that can still matter."""
    first = min([now, *(one.told.at for one in waiting if collected_as(one.told))])
    found = await session.execute(
        select(*_TOLD, AlertDelivery.delivered_at)
        .join(AlertDelivery, AlertDelivery.audit_seq == AuditEvent.seq)
        .where(
            AlertDelivery.channel_id == _EMAIL,
            # One row for each email
            AlertDelivery.audit_seq == AlertDelivery.sent_as,
            AlertDelivery.delivered_at > first - PAUSE,
            AuditEvent.kind.in_(COLLECTED_KINDS),
        )
    )
    delivered = defaultdict[Collected, list[datetime]](list)
    for row in found:
        if group := collected_as(_told(row)):
            delivered[group].append(row.delivered_at)
    return delivered


def _told(row: Row[*tuple[Any, ...]]) -> Told:
    return Told(row.seq, row.kind, row.at, row.ip, row.details)


def _rows_of(due: Due) -> Update:
    # One list, and not one value for each number: so it is the same command for one alert and for 10,000
    numbers = literal([one.seq for one in due.told], ARRAY(BigInteger))
    return update(AlertDelivery).where(*_NOT_DELIVERED, AlertDelivery.audit_seq == any_(numbers))
