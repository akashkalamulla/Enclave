"""How often each address has tried to sign in (D39).

A try is counted before its slow calculation. Counted after it, fifty tries at the same moment would all get
through, because none of them would know of the others.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta

from fastapi import APIRouter
from sqlalchemy import CheckConstraint, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from enclave.auth.limits import Standing, TriesLeft, is_locked, next_lock, numbers_for_the_page, one_more
from enclave.auth.parts import Parts, ServerParts
from enclave.auth.passwords import Place
from enclave.auth.sessions import AuthMethod
from enclave.auth.traces import leave_trace
from enclave.db import Base
from enclave.errors import Refused
from enclave.events import Kind
from enclave.ip import VisitorIp


class IpLockout(Base):
    """One address that has tried, in the form of `enclave.ip`."""

    __tablename__ = "ip_lockout"
    __table_args__ = (CheckConstraint("tries >= 0 AND locks >= 0", name="counts"),)

    ip: Mapped[str] = mapped_column(primary_key=True)
    # Since its last lock
    tries: Mapped[int] = mapped_column(server_default="0")
    # So many in a row. Each one is longer than the one before
    locks: Mapped[int] = mapped_column(server_default="0")
    # Empty after a complete sign-in
    last_try_at: Mapped[datetime | None]
    locked_until: Mapped[datetime | None]


# In the order of the fields of `Standing`
_STANDING = (IpLockout.tries, IpLockout.locks, IpLockout.last_try_at, IpLockout.locked_until)


@dataclass(frozen=True)
class CountedTry:
    """A try that counts as a wrong one already."""

    ip: str
    method: AuthMethod
    # In the line of the passwords, for everything that it has to calculate
    place: Place
    # How its address stands with it
    standing: Standing

    def lock_minutes(self, standing_now: Standing) -> int | None:
        """How long the lock is that this try has set. None: it has set none, or that lock is gone again."""
        until = self.standing.locked_until
        if until is None or until != standing_now.locked_until:
            return None
        return next_lock(self.standing.locks - 1) // timedelta(minutes=1)


@asynccontextmanager
async def counted_try(parts: Parts, ip: str, method: AuthMethod) -> AsyncIterator[CountedTry]:
    """Count a try, and then give it a place in the line of the passwords until the end of the block.

    `Refused` when the address is locked. `Busy` when too many are waiting, and that costs no try.
    The count is saved before the block begins. So it stays, whatever breaks in the block or after it,
    and only `forget_tries` takes it back. Not a dependency of the route: those run before FastAPI looks at
    the body, and a request with a wrong form must not cost a try.
    """
    place: Place | None = None
    try:
        async with parts.counting_line.turn(ip), parts.sessions.begin() as session:
            standing, now = await _lock_row(session, ip)
            if is_locked(standing, now):
                await leave_trace(session, ip, Kind.ADDRESS_BLOCKED, method=method)
            else:
                standing = one_more(standing, now)
                # Before the count is saved. When the line is full, this undoes it
                place = parts.passwords.take_place()
                await _save(session, ip, standing)
        if place is None:
            raise refusal(standing, now)
        yield CountedTry(ip, method, place, standing)
    finally:
        if place:
            place.leave()


async def forget_tries(session: AsyncSession, ip: str) -> None:
    """After a complete sign-in, this address begins at zero. It also ends the lock that this try has set."""
    await _save(session, ip, Standing())


async def standing_of(session: AsyncSession, ip: str) -> tuple[Standing, datetime]:
    """How an address stands, and what time it is in the database. It changes nothing."""
    found = (await session.execute(select(*_STANDING).where(IpLockout.ip == ip))).one_or_none()
    now = (await session.execute(select(func.clock_timestamp()))).scalar_one()
    return Standing(*found) if found else Standing(), now


def refusal(standing: Standing, now: datetime) -> Refused:
    """The "no" of every sign-in. It depends only on the address, never on what was wrong."""
    numbers = numbers_for_the_page(standing, now)
    if numbers.tries_left:
        return Refused(401, "wrong_sign_in", **asdict(numbers))
    return Refused(423, "locked", {"Retry-After": str(numbers.lock_seconds)}, **asdict(numbers))


async def _lock_row(session: AsyncSession, ip: str) -> tuple[Standing, datetime]:
    """One command, also for a new address. So two tries never both believe that they are the first."""
    added = insert(IpLockout).values(ip=ip)
    # It changes nothing. But only who changes a row gets it, and waits until nobody else has it
    unchanged = added.on_conflict_do_update(index_elements=[IpLockout.ip], set_={"tries": IpLockout.tries})
    # Not now(): that is the time from before the wait
    found = (await session.execute(unchanged.returning(*_STANDING, func.clock_timestamp()))).one()
    *standing, now = found
    return Standing(*standing), now


async def _save(session: AsyncSession, ip: str, standing: Standing) -> None:
    await session.execute(update(IpLockout).where(IpLockout.ip == ip).values(asdict(standing)))


router = APIRouter()


@router.get("/auth/tries")
async def tries_left(ip: VisitorIp, parts: ServerParts) -> TriesLeft:
    """What the sign-in page shows before the first try, and after a reload."""
    async with parts.sessions() as session:
        return numbers_for_the_page(*await standing_of(session, ip))
