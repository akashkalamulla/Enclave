"""Signing in with email, password and a code, all three in one request.

Every "no" is the same answer after the same work. So nobody learns which of the three was wrong,
not from the words and not from the time it takes.
"""

import hmac
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from enum import StrEnum, auto
from math import ceil
from typing import Literal, NoReturn
from uuid import UUID

from fastapi import APIRouter, Response
from pydantic import BaseModel, SecretStr
from sqlalchemy import func, literal, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.dml import ReturningUpdate

from enclave.auth import totp
from enclave.auth.fields import AppCode, Input, TypedEmail, TypedPassword
from enclave.auth.limits import codes_closed_until, one_more_wrong_code
from enclave.auth.parts import Parts, ServerParts
from enclave.auth.passwords import Place
from enclave.auth.recovery import RecoveryCode, RecoveryCodeText, codes_left
from enclave.auth.sessions import AuthMethod, end_all_sessions, start_session
from enclave.auth.traces import count_attempt, leave_trace
from enclave.auth.tries import CountedTry, counted_try, forget_tries, refusal, standing_of
from enclave.db import DbSession
from enclave.errors import may_answer
from enclave.events import Actor, Kind, record_event
from enclave.ip import VisitorIp
from enclave.owner import Owner, read_owner

# In a row, with the right password. Then the password is probably known to somebody else (D36)
WRONG_CODES_UNTIL_THE_TRIPWIRE = 3

router = APIRouter()


class Mistake(StrEnum):
    """Why a try was refused. Only for the traces in the database, never for the answer."""

    SETUP_NOT_FINISHED = auto()
    WRONG_EMAIL = auto()
    WRONG_PASSWORD = auto()
    WRONG_CODE = auto()
    USED_CODE = auto()
    # Codes from the app are refused for now, also the right ones. Nobody has looked at this one
    APP_CODES_CLOSED = auto()


# They count for the tripwire, and for the limit of the whole account
WITH_THE_RIGHT_PASSWORD = frozenset({Mistake.WRONG_CODE, Mistake.USED_CODE, Mistake.APP_CODES_CLOSED})


class Credentials(Input):
    email: TypedEmail
    password: TypedPassword


class WithApp(Credentials):
    code: AppCode


class WithRecoveryCode(Credentials):
    recovery_code: RecoveryCodeText


class SignedInBody(BaseModel):
    """`new_password`: the tripwire has fired. This session can only set a new password."""

    next: Literal["done", "new_password"]


class RecoveredBody(SignedInBody):
    """Only after the sign-in: before it, the number would tell a stranger something."""

    codes_left: int


@dataclass(frozen=True)
class TypedCode:
    """The code that came with the password."""

    # It is or was one of ours, perhaps used before
    known: bool
    # The one command that uses it up. It changes a row only if the code is still good.
    # So when two requests bring the same code at the same moment, the database lets only one of them in
    use_up: ReturningUpdate[tuple[UUID]]


@dataclass(frozen=True)
class WrongCodes:
    """What the owner's row knows about codes that came with the right password. The names are its columns."""

    # In a row
    wrong_codes: int
    # When they came, for the limit of the whole account
    wrong_code_times: list[datetime]
    # The tripwire has fired. Only a new password ends that
    must_change_password: bool

    def after(self, mistake: Mistake | None, now: datetime) -> WrongCodes:
        """With one more try. It was a good one without a mistake."""
        wrong_codes, times = self.wrong_codes, self.wrong_code_times
        if mistake in WITH_THE_RIGHT_PASSWORD:
            wrong_codes += 1
            times = one_more_wrong_code(times, now)
        elif mistake is None and not self.must_change_password:
            # The times stay. Otherwise a thief gets ten new tries each time the owner signs in
            wrong_codes = 0
        fired = self.must_change_password or wrong_codes >= WRONG_CODES_UNTIL_THE_TRIPWIRE
        return WrongCodes(wrong_codes, times, must_change_password=fired)


@router.post("/auth/password", responses=may_answer(401, 413, 422, 423, 503))
async def sign_in_with_app(
    body: WithApp, ip: VisitorIp, parts: ServerParts, session: DbSession, response: Response
) -> SignedInBody:
    """Email, password and the code from the authenticator app."""
    async with counted_try(parts, ip, AuthMethod.APP_CODE) as counted:
        owner = await _finished_owner(parts, session, counted)
        code = _code_of_app(parts, owner, body.code)
        mistake = await _mistake_before_the_code(counted.place, owner, body)
        async with parts.turns.to_decide():
            next_step = await _decide(session, response, counted, owner, mistake, code)
    await record_event(
        session,
        Kind.SIGNED_IN,
        Actor.OWNER,
        ip,
        method=counted.method,
        only_new_password=next_step == "new_password",
    )
    return SignedInBody(next=next_step)


@router.post("/auth/recovery-code", responses=may_answer(401, 413, 422, 423, 503))
async def sign_in_with_recovery_code(
    body: WithRecoveryCode, ip: VisitorIp, parts: ServerParts, session: DbSession, response: Response
) -> RecoveredBody:
    """Email, password and one recovery code, for who has no phone at hand."""
    async with counted_try(parts, ip, AuthMethod.RECOVERY_CODE) as counted:
        owner = await _finished_owner(parts, session, counted)
        code = await _recovery_code(parts, counted.place, owner, body.recovery_code)
        mistake = await _mistake_before_the_code(counted.place, owner, body)
        async with parts.turns.to_decide():
            next_step = await _decide(session, response, counted, owner, mistake, code)
    left = await codes_left(session)
    await record_event(
        session,
        Kind.RECOVERY_CODE_USED,
        Actor.OWNER,
        ip,
        codes_left=left,
        only_new_password=next_step == "new_password",
    )
    return RecoveredBody(next=next_step, codes_left=left)


async def _finished_owner(parts: Parts, session: AsyncSession, counted: CountedTry) -> Owner:
    owner = await read_owner(parts.sessions)
    if owner is None or owner.setup_finished_at is None:
        # Faster than the other "no". That tells nobody anything: GET /setup says it too
        async with parts.turns.to_decide():
            await _refuse(session, counted, Mistake.SETUP_NOT_FINISHED)
    return owner


def _code_of_app(parts: Parts, owner: Owner, typed: str) -> TypedCode:
    step, known = None, False
    if owner.totp_secret_enc is not None:
        key = parts.server_key.unseal(owner.totp_secret_enc, totp.KEY_PURPOSE).decode()
        now = parts.clock()
        step = totp.accepted_step(key, typed, now, owner.totp_last_step)
        known = totp.accepted_step(key, typed, now, last_step=None) is not None
    step = totp.NO_STEP if step is None else step
    return TypedCode(
        known=known,
        use_up=update(Owner)
        .where(Owner.totp_last_step < step)
        .values(totp_last_step=step)
        .returning(Owner.id),
    )


async def _recovery_code(parts: Parts, place: Place, owner: Owner, typed: SecretStr) -> TypedCode:
    async with parts.sessions() as session:
        ours = list(await session.scalars(select(RecoveryCode.code_hash)))
    # All codes have the same salt. So one calculation shows if this is one of them.
    # Without any code there is no salt. Then another one does, because nothing can be found anyway
    hashed = await place.hash_like(typed, ours[0] if ours else owner.password_hash)
    return TypedCode(
        known=hashed in ours,
        use_up=update(RecoveryCode)
        .where(RecoveryCode.code_hash == hashed, RecoveryCode.used_at.is_(None))
        .values(used_at=func.now())
        .returning(RecoveryCode.id),
    )


async def _mistake_before_the_code(place: Place, owner: Owner, body: Credentials) -> Mistake | None:
    # Always calculated, also for a wrong email. Otherwise that answer would be much faster
    password_fits = await place.fits(body.password, owner.password_hash)
    if not _same_email(body.email, owner.email):
        return Mistake.WRONG_EMAIL
    return None if password_fits else Mistake.WRONG_PASSWORD


def _same_email(typed: str, real: str) -> bool:
    return hmac.compare_digest(typed.strip().casefold().encode(), real.strip().casefold().encode())


async def _decide(
    session: AsyncSession,
    response: Response,
    counted: CountedTry,
    owner: Owner,
    mistake: Mistake | None,
    code: TypedCode,
) -> Literal["done", "new_password"]:
    """Start a session, or count the wrong code and refuse. All slow calculations are done before this.

    Every "no" sends the same commands to the database, also when one of them has nothing to do.
    After a "yes", the route still has to write its entry into the audit log.
    """
    # Every sign-in waits here until the one before it is saved. So they count one after the other
    row = (
        await session.execute(
            select(
                Owner.password_hash,
                Owner.wrong_codes,
                Owner.wrong_code_times,
                Owner.must_change_password,
                func.clock_timestamp().label("now"),
            ).with_for_update()
        )
    ).one()
    before, now = WrongCodes(row.wrong_codes, row.wrong_code_times, row.must_change_password), row.now
    if mistake is None and row.password_hash != owner.password_hash:
        # While we calculated, somebody has saved a new one
        mistake = Mistake.WRONG_PASSWORD
    was_closed = codes_closed_until(before.wrong_code_times, now) is not None
    if mistake is None and was_closed and counted.method is AuthMethod.APP_CODE:
        # Before the command that uses it up. So a right one still works after the new password
        mistake = Mistake.APP_CODES_CLOSED
    used_up = await session.scalar(code.use_up.where(literal(mistake is None)))
    if mistake is None and used_up is None:
        mistake = Mistake.USED_CODE if code.known else Mistake.WRONG_CODE

    after = before.after(mistake, now)
    await session.execute(update(Owner).values(asdict(after)))
    # Only at the moment when it fires. Later wrong codes must not end the session that sets the new password
    fires = after.must_change_password and not before.must_change_password
    await end_all_sessions(session, only_if=fires)
    if mistake:
        await _refuse(
            session,
            counted,
            mistake,
            tripwire_fires=fires,
            closes_until=None if was_closed else codes_closed_until(after.wrong_code_times, now),
            # No flood may hide a try with the right password, until the limit is reached
            always=fires or (mistake in WITH_THE_RIGHT_PASSWORD and not was_closed),
        )
    await start_session(session, response, counted.method, counted.ip)
    await forget_tries(session, counted.ip)
    await count_attempt(session, counted.ip, counted.method, "signed_in", reason=None)
    return "new_password" if after.must_change_password else "done"


async def _refuse(
    session: AsyncSession,
    counted: CountedTry,
    mistake: Mistake,
    *,
    tripwire_fires: bool = False,
    closes_until: datetime | None = None,
    always: bool = False,
) -> NoReturn:
    """Say no, and keep why. However much happens at once, it is one entry, and the worst gives it its name.

    `closes_until`: with this try, codes from the app are refused until then. `always`: it has an entry of
    its own also without a place in the log.
    """
    # As it stands now: in the meantime, another try from there may have locked it, or signed in
    standing, now = await standing_of(session, counted.ip)
    locked_minutes = counted.lock_minutes(standing)
    if tripwire_fires:
        kind = Kind.TRIPWIRE_FIRED
    elif closes_until:
        kind = Kind.APP_CODES_CLOSED
    elif locked_minutes:
        kind = Kind.ADDRESS_LOCKED
    else:
        kind = Kind.SIGN_IN_REFUSED
    await leave_trace(
        session,
        counted.ip,
        kind,
        method=counted.method,
        reason=mistake,
        always=always,
        locked_minutes=locked_minutes,
        closed_minutes=ceil((closes_until - now) / timedelta(minutes=1)) if closes_until else None,
    )
    raise refusal(standing, now)
