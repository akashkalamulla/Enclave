"""The sessions: who is signed in, for how long, and what this session may do right now."""

import hashlib
import hmac
import secrets
from collections.abc import Callable, Collection
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from fastapi.requests import HTTPConnection
from pydantic import BaseModel
from sqlalchemy import CheckConstraint, ColumnElement, func, insert, literal, select, true, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from enclave.auth.parts import ServerParts
from enclave.db import Base, DbSession
from enclave.errors import Denied, may_answer
from enclave.events import Actor, Kind, record_event
from enclave.ip import VisitorIp
from enclave.owner import Owner

# The browser takes a cookie with this beginning only if it is Secure and belongs to exactly this address
SESSION_COOKIE = "__Host-enclave"
CSRF_COOKIE = "__Host-enclave_csrf"
CSRF_HEADER = "X-CSRF-Token"
# With "1", nobody has clicked for this request: the page has sent it by itself
NO_CLICK_HEADER = "X-No-Click"

LONGEST = timedelta(hours=12)
WITHOUT_A_CLICK = timedelta(minutes=30)
# A click is written down at most once a minute. Otherwise every request would change the database
BETWEEN_TWO_NOTES = timedelta(minutes=1)

# These never change anything, so another website can't do harm with them
_ONLY_READING = {"GET", "HEAD", "OPTIONS"}


class AuthMethod(StrEnum):
    """How this session began. The second and the third one also needed the password."""

    SETUP = "setup"
    APP_CODE = "password_totp"
    RECOVERY_CODE = "recovery_code"


class OwnerSession(Base):
    """One sign-in of the owner. An ended one stays, as a trace."""

    __tablename__ = "session"
    # A fingerprint has 32 bytes. So the token itself, which is longer, can never get into the database
    __table_args__ = (CheckConstraint("octet_length(token_hash) = 32", name="token_hashed"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    token_hash: Mapped[bytes] = mapped_column(unique=True)
    auth_method: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    expires_at: Mapped[datetime]
    last_active_at: Mapped[datetime] = mapped_column(server_default=func.now())
    revoked_at: Mapped[datetime | None]
    # Where it began, in the form of `enclave.ip`. Empty for a session from before feature 6
    ip: Mapped[str | None]


class SignedOut(Denied):
    def __init__(self) -> None:
        super().__init__(401, "signed_out")


# Start and end


async def start_session(session: AsyncSession, response: Response, method: AuthMethod, ip: str) -> None:
    """Sign this browser in. It gets the token, and the database gets only its fingerprint."""
    token = secrets.token_urlsafe(32)
    await session.execute(
        insert(OwnerSession).values(
            token_hash=_fingerprint(token), auth_method=method, expires_at=func.now() + LONGEST, ip=ip
        )
    )
    _set_cookie(response, SESSION_COOKIE, token)
    _set_cookie(response, CSRF_COOKIE, _csrf_value(token))


async def end_all_sessions(session: AsyncSession, *, only_if: bool = True) -> None:
    """Sign out everywhere. With `only_if=False` it ends none, and nobody can see that from the time it takes.

    Change the row of the owner before you call this. Everybody takes the two tables in this order,
    so two requests never wait for each other for ever.
    """
    await session.execute(
        update(OwnerSession)
        .where(OwnerSession.revoked_at.is_(None), literal(only_if))
        .values(revoked_at=func.now())
    )


def _set_cookie(response: Response, name: str, value: str, max_age: int | None = None) -> None:
    response.set_cookie(
        name,
        value,
        max_age=int(LONGEST.total_seconds()) if max_age is None else max_age,
        path="/",
        secure=True,
        httponly=name != CSRF_COOKIE,
        samesite="strict",
    )


def _fingerprint(token: str) -> bytes:
    # A plain hash is enough: nobody can guess 256 random bits
    return hashlib.sha256(token.encode()).digest()


def _csrf_value(token: str) -> str:
    # For this one purpose. So who sees it learns nothing about the token or about its fingerprint
    return hmac.digest(token.encode(), b"enclave csrf 1", "sha256").hex()


# Who is it, and what may they do?


class Stage(StrEnum):
    """What the owner is in the middle of. The value is the answer of every route that is closed right now."""

    SETTING_UP = "setup_not_finished"
    AFTER_TRIPWIRE = "new_password_needed"
    # The setup of the app and a new password are closed then: both would need step-up, and that is feature 7
    READY = "step_up_needed"


@dataclass(frozen=True)
class Visitor:
    """Who sends this request, or opens this live line."""

    session_id: UUID
    method: AuthMethod
    stage: Stage
    # Of this request. A device on its way can have another one than at the sign-in
    ip: str


def _still_open() -> tuple[ColumnElement[bool], ...]:
    return (
        OwnerSession.revoked_at.is_(None),
        OwnerSession.expires_at > func.now(),
        OwnerSession.last_active_at > func.now() - WITHOUT_A_CLICK,
    )


async def _visitor(connection: HTTPConnection, parts: ServerParts, ip: VisitorIp) -> Visitor:
    token = connection.cookies.get(SESSION_COOKIE)
    if not token:
        raise SignedOut
    # A live line has no method. It only reads, and it asks itself from which page it comes
    if connection.scope.get("method", "GET") not in _ONLY_READING and not _has_csrf_value(connection, token):
        raise Denied(403, "csrf_failed")
    # Saved at once. Otherwise two requests of the same page would wait for each other
    async with parts.sessions.begin() as session:
        found = (
            await session.execute(
                select(
                    OwnerSession.id,
                    OwnerSession.auth_method,
                    (OwnerSession.last_active_at < func.now() - BETWEEN_TWO_NOTES).label("write_it_down"),
                    Owner.setup_finished_at,
                    Owner.must_change_password,
                )
                .join(Owner, true())
                .where(OwnerSession.token_hash == _fingerprint(token), *_still_open())
            )
        ).one_or_none()
        if found is None:
            raise SignedOut
        if found.write_it_down and _is_click(connection):
            await session.execute(
                update(OwnerSession).where(OwnerSession.id == found.id).values(last_active_at=func.now())
            )
    # It comes from the row of the owner and not from the session, so it can never be out of date
    if found.setup_finished_at is None:
        stage = Stage.SETTING_UP
    elif found.must_change_password:
        stage = Stage.AFTER_TRIPWIRE
    else:
        stage = Stage.READY
    return Visitor(found.id, AuthMethod(found.auth_method), stage, ip)


def _has_csrf_value(connection: HTTPConnection, token: str) -> bool:
    # As bytes: with text, compare_digest breaks as soon as somebody sends a letter like "é"
    sent = connection.headers.get(CSRF_HEADER, "").encode()
    return hmac.compare_digest(sent, _csrf_value(token).encode())


def _is_click(connection: HTTPConnection) -> bool:
    """Otherwise a session would never end while an open page connects again, or loads what is new."""
    return connection.scope["type"] == "http" and connection.headers.get(NO_CLICK_HEADER) != "1"


AnySession = Annotated[Visitor, Depends(_visitor)]


def _only(stage: Stage) -> Callable[[Visitor], Visitor]:
    def check(visitor: AnySession) -> Visitor:
        if visitor.stage is not stage:
            raise Denied(403, visitor.stage)
        return visitor

    return check


# The normal one for a route. So a new route is closed during the setup and after the tripwire
SignedIn = Annotated[Visitor, Depends(_only(Stage.READY))]
SettingUp = Annotated[Visitor, Depends(_only(Stage.SETTING_UP))]
ChoosingPassword = Annotated[Visitor, Depends(_only(Stage.AFTER_TRIPWIRE))]


async def open_sessions(session: AsyncSession, ids: Collection[UUID]) -> set[UUID]:
    """Which of these have not ended yet."""
    return set(await session.scalars(select(OwnerSession.id).where(OwnerSession.id.in_(ids), *_still_open())))


async def check_still_signed_in(session: AsyncSession, visitor: Visitor) -> None:
    """SignedOut if somebody has ended this session since the request began.

    Call it after you changed the row of the owner. From then on, nobody else can end all sessions.
    """
    if not await session.scalar(
        select(OwnerSession.id).where(OwnerSession.id == visitor.session_id, *_still_open())
    ):
        raise SignedOut


# The routes

router = APIRouter()


class SessionBody(BaseModel):
    id: UUID
    method: AuthMethod
    created_at: datetime
    last_active_at: datetime
    ip: str | None
    this_one: bool


class SessionsBody(BaseModel):
    sessions: list[SessionBody]


@router.get("/sessions", responses=may_answer(401, 403))
async def list_sessions(visitor: SignedIn, session: DbSession) -> SessionsBody:
    """Where the owner is signed in, the newest first."""
    found = await session.scalars(
        select(OwnerSession).where(*_still_open()).order_by(OwnerSession.created_at.desc(), OwnerSession.id)
    )
    return SessionsBody(
        sessions=[
            SessionBody(
                id=one.id,
                method=AuthMethod(one.auth_method),
                created_at=one.created_at,
                last_active_at=one.last_active_at,
                ip=one.ip,
                this_one=one.id == visitor.session_id,
            )
            for one in found
        ]
    )


@router.post("/auth/logout", status_code=204, responses=may_answer(401, 403))
async def log_out(visitor: AnySession, session: DbSession, response: Response) -> None:
    """Sign out this browser."""
    for name in (SESSION_COOKIE, CSRF_COOKIE):
        _set_cookie(response, name, "", max_age=0)
    # When two requests do this at the same moment, only one of them really ends the session
    ended = await session.scalar(
        update(OwnerSession)
        .where(OwnerSession.id == visitor.session_id, OwnerSession.revoked_at.is_(None))
        .values(revoked_at=func.now())
        .returning(OwnerSession.id)
    )
    if ended:
        await record_event(session, Kind.SIGNED_OUT, Actor.OWNER, visitor.ip)
