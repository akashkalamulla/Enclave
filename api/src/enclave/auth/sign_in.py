"""Signing in with email, password and a code, all three in one request.

Every "no" is the same answer after the same work. So nobody learns which of the three was wrong,
not from the words and not from the time it takes.
"""

import hmac
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Response
from pydantic import BaseModel
from sqlalchemy import insert, literal, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.dml import ReturningUpdate

from enclave.auth import totp
from enclave.auth.attempts import LoginAttempt
from enclave.auth.fields import AppCode, Input, TypedEmail, TypedPassword
from enclave.auth.parts import Parts, ServerParts
from enclave.auth.sessions import AuthMethod, end_all_sessions, start_session
from enclave.db import DbSession
from enclave.errors import Refused, may_answer
from enclave.owner import Owner, read_owner

# In a row, with the right password. Then the password is probably known to somebody else (D36)
WRONG_CODES_UNTIL_THE_TRIPWIRE = 3

# Why a try was refused. Only for the trace in the database, never for the answer
type Mistake = Literal["setup_not_finished", "wrong_email", "wrong_password", "wrong_code", "used_code"]

router = APIRouter()


class Credentials(Input):
    email: TypedEmail
    password: TypedPassword


class WithApp(Credentials):
    code: AppCode


class SignedInBody(BaseModel):
    """`new_password`: the tripwire has fired. This session can only set a new password."""

    next: Literal["done", "new_password"]


@dataclass(frozen=True)
class TypedCode:
    """The code that came with the password."""

    method: AuthMethod
    # It is or was one of ours, perhaps used before
    known: bool
    # The one command that uses it up. It changes a row only if the code is still good.
    # So when two requests bring the same code at the same moment, the database lets only one of them in
    use_up: ReturningUpdate[tuple[UUID]]


@router.post("/auth/password", responses=may_answer(401, 422, 503))
async def sign_in_with_app(
    body: WithApp, parts: ServerParts, session: DbSession, response: Response
) -> SignedInBody:
    """Email, password and the code from the authenticator app."""
    owner = await _finished_owner(parts, session, AuthMethod.APP_CODE)
    code = _code_of_app(parts, owner, body.code)
    mistake = await _mistake_before_the_code(parts, owner, body)
    return SignedInBody(next=await _decide(session, response, owner, mistake, code))


async def _finished_owner(parts: Parts, session: AsyncSession, method: AuthMethod) -> Owner:
    owner = await read_owner(parts.sessions)
    if owner is None or owner.setup_finished_at is None:
        # Faster than the other "no". That tells nobody anything: GET /setup says it too
        await _leave_a_trace(session, method, "setup_not_finished")
        raise Refused(401, "wrong_sign_in")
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


async def _mistake_before_the_code(parts: Parts, owner: Owner, body: Credentials) -> Mistake | None:
    # Always calculated, also for a wrong email. Otherwise that answer would be much faster
    password_fits = await parts.passwords.fits(body.password, owner.password_hash)
    if not _same_email(body.email, owner.email):
        return "wrong_email"
    return None if password_fits else "wrong_password"


def _same_email(typed: str, real: str) -> bool:
    return hmac.compare_digest(typed.strip().casefold().encode(), real.strip().casefold().encode())


async def _decide(
    session: AsyncSession, response: Response, owner: Owner, mistake: Mistake | None, code: TypedCode
) -> Literal["done", "new_password"]:
    """Start a session, or count the wrong code and refuse. All slow calculations are done before this.

    Every "no" sends the same commands to the database, also when one of them has nothing to do.
    """
    # Every sign-in waits here for the one before it. So they count one after the other
    before = (
        await session.execute(
            select(Owner.password_hash, Owner.wrong_codes, Owner.must_change_password).with_for_update()
        )
    ).one()
    if mistake is None and before.password_hash != owner.password_hash:
        # While we calculated, somebody has saved a new one
        mistake = "wrong_password"
    used_up = await session.scalar(code.use_up.where(literal(mistake is None)))
    if mistake is None and used_up is None:
        mistake = "used_code" if code.known else "wrong_code"

    wrong_codes = before.wrong_codes
    if mistake in ("wrong_code", "used_code"):
        wrong_codes += 1
    elif mistake is None and not before.must_change_password:
        wrong_codes = 0
    must_change = before.must_change_password or wrong_codes >= WRONG_CODES_UNTIL_THE_TRIPWIRE
    await session.execute(update(Owner).values(wrong_codes=wrong_codes, must_change_password=must_change))
    # Only at the moment when it fires. Later wrong codes must not end the session that sets the new password
    await end_all_sessions(session, only_if=must_change and not before.must_change_password)
    await _leave_a_trace(session, code.method, mistake)
    if mistake:
        raise Refused(401, "wrong_sign_in")
    await start_session(session, response, code.method)
    return "new_password" if must_change else "done"


async def _leave_a_trace(session: AsyncSession, method: AuthMethod, mistake: Mistake | None) -> None:
    await session.execute(
        insert(LoginAttempt).values(
            method=method, result="refused" if mistake else "signed_in", reason=mistake
        )
    )
