"""The way back in after the tripwire: the owner must choose another password."""

from fastapi import APIRouter, Response
from sqlalchemy import false, update

from enclave.auth.fields import Input, NewPassword
from enclave.auth.parts import ServerParts
from enclave.auth.sessions import (
    ChoosingPassword,
    SignedOut,
    check_still_signed_in,
    end_all_sessions,
    start_session,
)
from enclave.auth.sign_in import SignedInBody
from enclave.db import DbSession
from enclave.errors import Denied, may_answer
from enclave.events import Actor, Kind, record_event
from enclave.owner import Owner, read_owner

router = APIRouter()


class NewPasswordBody(Input):
    new_password: NewPassword


@router.put("/security/password", responses=may_answer(400, 401, 403, 413, 422, 503))
async def set_new_password(
    body: NewPasswordBody,
    visitor: ChoosingPassword,
    parts: ServerParts,
    session: DbSession,
    response: Response,
) -> SignedInBody:
    """Save another password. It ends the alarm and every session, and this browser gets a new one."""
    owner = await read_owner(parts.sessions)
    if owner is None:
        raise SignedOut
    with parts.passwords.take_place() as place:
        if await place.fits(body.new_password, owner.password_hash):
            raise Denied(400, "same_password")
        new_hash = await place.hash(body.new_password)

    # When two browsers do this at the same moment, the second one finds the alarm ended and its session too
    changed = await session.scalar(
        update(Owner)
        .where(Owner.must_change_password, Owner.password_hash == owner.password_hash)
        .values(password_hash=new_hash, must_change_password=false(), wrong_codes=0, wrong_code_times=[])
        .returning(Owner.id)
    )
    await check_still_signed_in(session, visitor)
    if changed is None:
        raise SignedOut
    await end_all_sessions(session)
    await start_session(session, response, visitor.method, visitor.ip)
    await record_event(session, Kind.PASSWORD_CHANGED, Actor.OWNER, visitor.ip)
    return SignedInBody(next="done")
