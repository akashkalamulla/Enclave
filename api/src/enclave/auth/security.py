"""What the page Security shows. The switches come with feature 7, because each change needs step-up."""

from fastapi import APIRouter
from pydantic import BaseModel

from enclave.auth.limits import LOCKS, TRIES
from enclave.auth.recovery import codes_left
from enclave.auth.sessions import SignedIn
from enclave.db import DbSession
from enclave.errors import may_answer

router = APIRouter()


class SecurityBody(BaseModel):
    """Only what really holds today. So nothing about countries or Tor: nobody checks them yet (D39).

    `lock_seconds`: how long the first lock of an address lasts, the second one in a row, and the third.
    """

    recovery_codes_left: int
    tries_until_lock: int
    lock_seconds: list[int]


@router.get("/security", responses=may_answer(401, 403))
async def read_security(visitor: SignedIn, session: DbSession) -> SecurityBody:
    """The recovery codes that are left, and the rules for wrong sign-ins."""
    return SecurityBody(
        recovery_codes_left=await codes_left(session),
        tries_until_lock=TRIES,
        lock_seconds=[int(lock.total_seconds()) for lock in LOCKS],
    )
