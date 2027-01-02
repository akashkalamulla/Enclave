"""Signing in with email, password and a code, all three in one request.

Every "no" is the same answer after the same work. So nobody learns which of the three was wrong,
not from the words and not from the time it takes.
"""

import hmac
from dataclasses import dataclass
from enum import StrEnum, auto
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
from enclave.auth.traces import count_attempt
from enclave.auth.tries import counted_try, forget_tries, refusal, standing_of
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

    method: AuthMethod
    # It is or was one of ours, perhaps used before
    known: bool
    # The one command that uses it up. It changes a row only if the code is still good.
    # So when two requests bring the same code at the same moment, the database lets only one of them in
    use_up: ReturningUpdate[tuple[UUID]]


@router.post("/auth/password", responses=may_answer(401, 413, 422, 423, 503))
async def sign_in_with_app(
    body: WithApp, ip: VisitorIp, parts: ServerParts, session: DbSession, response: Response
) -> SignedInBody:
    """Email, password and the code from the authenticator app."""
    async with counted_try(parts, ip, AuthMethod.APP_CODE) as counted:
        owner = await _finished_owner(parts, session, ip, AuthMethod.APP_CODE)
        code = _code_of_app(parts, owner, body.code)
        mistake = await _mistake_before_the_code(counted.place, owner, body)
    next_step = await _decide(session, response, ip, owner, mistake, code)
    await record_event(
        session,
        Kind.SIGNED_IN,
        Actor.OWNER,
        ip,
        method=code.method,
        only_new_password=next_step == "new_password",
    )
    return SignedInBody(next=next_step)


@router.post("/auth/recovery-code", responses=may_answer(401, 413, 422, 423, 503))
async def sign_in_with_recovery_code(
    body: WithRecoveryCode, ip: VisitorIp, parts: ServerParts, session: DbSession, response: Response
) -> RecoveredBody:
    """Email, password and one recovery code, for who has no phone at hand."""
    async with counted_try(parts, ip, AuthMethod.RECOVERY_CODE) as counted:
        owner = await _finished_owner(parts, session, ip, AuthMethod.RECOVERY_CODE)
        code = await _recovery_code(parts, counted.place, owner, body.recovery_code)
        mistake = await _mistake_before_the_code(counted.place, owner, body)
    next_step = await _decide(session, response, ip, owner, mistake, code)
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


async def _finished_owner(parts: Parts, session: AsyncSession, ip: str, method: AuthMethod) -> Owner:
    owner = await read_owner(parts.sessions)
    if owner is None or owner.setup_finished_at is None:
        # Faster than the other "no". That tells nobody anything: GET /setup says it too
        await _refuse(session, ip, method, Mistake.SETUP_NOT_FINISHED)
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
        method=AuthMethod.APP_CODE,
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
        method=AuthMethod.RECOVERY_CODE,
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
    ip: str,
    owner: Owner,
    mistake: Mistake | None,
    code: TypedCode,
) -> Literal["done", "new_password"]:
    """Start a session, or count the wrong code and refuse. All slow calculations are done before this.

    Every "no" sends the same commands to the database, also when one of them has nothing to do.
    After a "yes", the route still has to write its entry into the audit log.
    """
    # Every sign-in waits here for the one before it. So they count one after the other
    before = (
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
    if mistake is None and before.password_hash != owner.password_hash:
        # While we calculated, somebody has saved a new one
        mistake = Mistake.WRONG_PASSWORD
    closed_until = codes_closed_until(before.wrong_code_times, before.now)
    mistake = await _look_at_the_code(session, code, mistake, app_is_closed=closed_until is not None)

    wrong_codes, times = before.wrong_codes, before.wrong_code_times
    if mistake in WITH_THE_RIGHT_PASSWORD:
        wrong_codes += 1
        times = one_more_wrong_code(times, before.now)
    elif mistake is None and not before.must_change_password:
        # The times stay. Otherwise a thief gets ten new tries each time the owner signs in
        wrong_codes = 0
    must_change = before.must_change_password or wrong_codes >= WRONG_CODES_UNTIL_THE_TRIPWIRE
    fires = must_change and not before.must_change_password
    await session.execute(
        update(Owner).values(
            wrong_codes=wrong_codes, wrong_code_times=times, must_change_password=must_change
        )
    )
    # Only at the moment when it fires. Later wrong codes must not end the session that sets the new password
    await end_all_sessions(session, only_if=fires)
    if mistake:
        await _refuse(session, ip, code.method, mistake, tripwire_fires=fires)
    await start_session(session, response, code.method, ip)
    await forget_tries(session, ip)
    await count_attempt(session, ip, code.method, "signed_in", reason=None)
    return "new_password" if must_change else "done"


async def _look_at_the_code(
    session: AsyncSession, code: TypedCode, mistake: Mistake | None, *, app_is_closed: bool
) -> Mistake | None:
    """What is wrong with this try, after a look at its code? A good code is used up with that."""
    if mistake is None and app_is_closed and code.method is AuthMethod.APP_CODE:
        # Before the command that uses it up. So a right one still works after the new password
        mistake = Mistake.APP_CODES_CLOSED
    used_up = await session.scalar(code.use_up.where(literal(mistake is None)))
    if mistake is None and used_up is None:
        return Mistake.USED_CODE if code.known else Mistake.WRONG_CODE
    return mistake


async def _refuse(
    session: AsyncSession, ip: str, method: AuthMethod, mistake: Mistake, *, tripwire_fires: bool = False
) -> NoReturn:
    """Say no, and keep why. The third wrong code is not one entry more, it only has another word."""
    # As it stands now: in the meantime, another try from there may have locked it, or signed in
    standing, now = await standing_of(session, ip)
    await count_attempt(session, ip, method, "refused", mistake)
    kind = Kind.TRIPWIRE_FIRED if tripwire_fires else Kind.SIGN_IN_REFUSED
    await record_event(session, kind, Actor.UNKNOWN, ip, method=method, reason=mistake)
    raise refusal(standing, now)
