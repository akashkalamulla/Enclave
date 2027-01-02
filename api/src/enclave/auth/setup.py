"""The first setup: email, password and authenticator app. It is open only until the first code."""

from fastapi import APIRouter, Response
from pydantic import BaseModel
from sqlalchemy import false, func, insert, null, text, update
from sqlalchemy.dialects.postgresql import insert as insert_or_replace
from sqlalchemy.ext.asyncio import AsyncSession

from enclave.auth import recovery, totp
from enclave.auth.fields import AppCode, Email, Input, NewPassword
from enclave.auth.parts import Parts, ServerParts
from enclave.auth.recovery import RecoveryCode
from enclave.auth.sessions import (
    AuthMethod,
    SettingUp,
    SignedOut,
    check_still_signed_in,
    end_all_sessions,
    start_session,
)
from enclave.auth.traces import leave_trace
from enclave.auth.tries import counted_try, forget_tries, standing_of
from enclave.db import DbSession
from enclave.errors import Denied, may_answer
from enclave.events import Actor, Kind, record_event
from enclave.ip import VisitorIp
from enclave.owner import Owner, read_owner

router = APIRouter()


class SetupState(BaseModel):
    open: bool


class NewOwner(Input):
    email: Email
    password: NewPassword


class NewApp(BaseModel):
    """`address` is what the QR code holds. `key` is for somebody who can't scan it."""

    address: str
    key: str


class FirstCode(Input):
    code: AppCode


class RecoveryCodes(BaseModel):
    """Only this one answer ever shows them."""

    recovery_codes: list[str]


@router.get("/setup")
async def setup_state(parts: ServerParts) -> SetupState:
    """So the page knows if it shows the setup or the sign-in."""
    return SetupState(open=await _is_open(parts))


@router.post("/setup", status_code=201, responses=may_answer(409, 413, 422, 423, 503))
async def start_setup(
    body: NewOwner, ip: VisitorIp, parts: ServerParts, session: DbSession, response: Response
) -> None:
    """Make the owner. Started again before the first code, it replaces the unfinished one."""
    # Only to save the slow calculation. `_save_unfinished_owner` is the one that decides
    if not await _is_open(parts):
        raise Denied(409, "setup_closed")
    # Nobody has shown yet that they are the owner. So it counts like a wrong try, until the setup is finished
    async with counted_try(parts, ip, AuthMethod.SETUP) as counted:
        password_hash = await counted.place.hash(body.password)
        async with parts.turns.to_decide():
            await _save_unfinished_owner(session, body.email, password_hash)
            await end_all_sessions(session)
            await start_session(session, response, AuthMethod.SETUP, ip)
            standing, _ = await standing_of(session, ip)
            await leave_trace(
                session,
                ip,
                Kind.SETUP_STARTED,
                method=AuthMethod.SETUP,
                locked_minutes=counted.lock_minutes(standing),
            )


async def _save_unfinished_owner(session: AsyncSession, email: str, password_hash: str) -> None:
    fresh = {
        "email": email,
        "password_hash": password_hash,
        "must_change_password": false(),
        "totp_secret_enc": null(),
        "totp_last_step": null(),
        "wrong_codes": 0,
        "wrong_code_times": [],
    }
    made = await session.scalar(
        insert_or_replace(Owner)
        .values(fresh)
        .on_conflict_do_update(
            # The index that allows only one owner
            index_elements=[text("(true)")],
            set_=fresh,
            where=Owner.setup_finished_at.is_(None),
        )
        .returning(Owner.id)
    )
    if made is None:
        raise Denied(409, "setup_closed")


@router.post("/security/totp", responses=may_answer(401, 403))
async def new_app(visitor: SettingUp, parts: ServerParts, session: DbSession) -> NewApp:
    """A key for the authenticator app. Each time a new one, and the one before is worth nothing."""
    key = totp.new_key()
    email = await session.scalar(
        update(Owner)
        .where(Owner.setup_finished_at.is_(None))
        .values(totp_secret_enc=parts.server_key.seal(key.encode(), totp.KEY_PURPOSE))
        .returning(Owner.email)
    )
    await check_still_signed_in(session, visitor)
    if email is None:
        raise SignedOut
    return NewApp(address=totp.setup_address(key, email), key=key)


@router.post("/security/totp/confirm", responses=may_answer(400, 401, 403, 413, 422, 503))
async def confirm_app(
    body: FirstCode, visitor: SettingUp, parts: ServerParts, session: DbSession, response: Response
) -> RecoveryCodes:
    """The first code from the app. It ends the setup for good, and the owner gets the recovery codes."""
    owner = await read_owner(parts.sessions)
    locked = owner.totp_secret_enc if owner else None
    if locked is None:
        raise Denied(400, "wrong_code")
    key = parts.server_key.unseal(locked, totp.KEY_PURPOSE).decode()
    step = totp.accepted_step(key, body.code, parts.clock(), last_step=None)
    if step is None:
        raise Denied(400, "wrong_code")
    with parts.passwords.take_place() as place:
        codes = await recovery.new_set(place)

    # It counts only for the key that was just checked. In the meantime, somebody may have asked for a new one
    finished = await session.scalar(
        update(Owner)
        .where(Owner.setup_finished_at.is_(None), Owner.totp_secret_enc == locked)
        .values(setup_finished_at=func.now(), totp_last_step=step)
        .returning(Owner.id)
    )
    if finished is None:
        await check_still_signed_in(session, visitor)
        raise Denied(400, "wrong_code")
    await session.execute(insert(RecoveryCode), [{"code_hash": hashed} for hashed in codes.values()])
    await end_all_sessions(session)
    await start_session(session, response, AuthMethod.APP_CODE, visitor.ip)
    await forget_tries(session, visitor.ip)
    await record_event(session, Kind.AUTHENTICATOR_ADDED, Actor.OWNER, visitor.ip)
    return RecoveryCodes(recovery_codes=list(codes))


async def _is_open(parts: Parts) -> bool:
    owner = await read_owner(parts.sessions)
    return owner is None or owner.setup_finished_at is None
