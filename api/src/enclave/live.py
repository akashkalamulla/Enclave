"""The live line: an open page hears at once what has happened (D38).

It only sends, and only what has happened and the number of the entry. The page asks the API for the rest.
"""

import asyncio
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import partial
from uuid import UUID

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, status
from pydantic import SecretStr
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from enclave.auth.sessions import SignedIn, open_sessions
from enclave.errors import Busy, Denied, error_ref
from enclave.events import Kind
from enclave.loops import first_of, start_every, until_it_works, within
from enclave.news import News, hear

# News can get lost. And when the time of a session is over, there are none
CHECK_SECONDS = 30
# For the database, to say which sessions are still open
ANSWER_SECONDS = 5
# For a page, to take one message. Who needs longer does not read
TAKE_SECONDS = 5
MOST_LINES = 20

# Why a line closes. The other reasons have official numbers, and everybody may use those from 4000 on
SESSION_ENDED = 4401

type Message = Mapping[str, str | int]

_LOCK: Message = {"event": "vault.lock_everywhere"}
_SIGNED_OUT: Message = {"event": "session.revoked"}


@dataclass(frozen=True)
class _End:
    """All that the page sees when its line closes."""

    number: int
    reason: str = ""


@dataclass(eq=False)
class _Line:
    """The way to one open page."""

    session_id: UUID
    # Without a limit: who does not read is gone after a few seconds
    waiting: asyncio.Queue[Message | _End] = field(default_factory=asyncio.Queue)


class Hub:
    """All open pages."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession], redis_url: SecretStr) -> None:
        self._sessions = sessions
        self._redis_url = redis_url
        self._check_now = asyncio.Event()
        self.lines: set[_Line] = set()

    async def run(self) -> None:
        """Tell the pages what happens. It ends only when it is cancelled."""
        async with asyncio.TaskGroup() as both:
            both.create_task(until_it_works("live_failed", partial(hear, self._redis_url, self._tell)))
            both.create_task(start_every(CHECK_SECONDS, "live_failed", self._check, self._check_now))

    async def serve(self, websocket: WebSocket, session_id: UUID) -> None:
        """Open the line of a page, and keep it until one of the two sides ends it."""
        if len(self.lines) >= MOST_LINES:
            raise Busy
        line = _Line(session_id)
        self.lines.add(line)
        try:
            await websocket.accept()
            # The session can have ended since the look at the cookie, and this line has not heard it
            self._check_now.set()
            await first_of(partial(_send, websocket, line), partial(_listen, websocket, line))
        except WebSocketDisconnect, TimeoutError:
            # The page has left, or it does not read. Nobody would hear a goodbye
            pass
        finally:
            self.lines.discard(line)

    def _tell(self, news: News) -> None:
        for line in self.lines:
            if news.alert:
                line.waiting.put_nowait({"event": "alert.new", "kind": news.kind, "seq": news.seq})
            if news.kind == Kind.TRIPWIRE_FIRED:
                line.waiting.put_nowait(_LOCK)
        # Every entry can be the end of a session
        self._check_now.set()

    async def _check(self) -> None:
        """Close the line of every session that has ended, for whatever reason."""
        lines = list(self.lines)
        if not lines:
            return
        try:
            still_open = await within(ANSWER_SECONDS, self._open_ones({line.session_id for line in lines}))
        except Exception as bug:
            # Better no line than one of a session that has ended. The page connects again
            no_answer = isinstance(bug, OSError | SQLAlchemyError)
            number = status.WS_1013_TRY_AGAIN_LATER if no_answer else status.WS_1011_INTERNAL_ERROR
            for line in lines:
                line.waiting.put_nowait(_End(number, error_ref(bug)))
            raise
        for line in lines:
            if line.session_id not in still_open:
                line.waiting.put_nowait(_SIGNED_OUT)
                line.waiting.put_nowait(_End(SESSION_ENDED))

    async def _open_ones(self, session_ids: set[UUID]) -> set[UUID]:
        async with self._sessions() as session:
            return await open_sessions(session, session_ids)


async def _send(websocket: WebSocket, line: _Line) -> None:
    """Everything that waits for this page, one after another. It is done when the line has closed."""
    while True:
        message = await line.waiting.get()
        async with asyncio.timeout(TAKE_SECONDS):
            if isinstance(message, _End):
                await websocket.close(message.number, message.reason)
                return
            await websocket.send_text(json.dumps(message))


async def _listen(websocket: WebSocket, line: _Line) -> None:
    """It is done when the page has left. Who says something is cut off: the line only sends."""
    while (await websocket.receive())["type"] != "websocket.disconnect":
        line.waiting.put_nowait(_End(status.WS_1008_POLICY_VIOLATION))


router = APIRouter()


async def _from_our_page(websocket: WebSocket) -> None:
    """For the cookie, every program on localhost is the same website. So the port counts here too."""
    if websocket.headers.get("origin") != websocket.app.state.settings.public_origin:
        raise Denied(403, "wrong_origin")


@router.websocket("/ws", dependencies=[Depends(_from_our_page)])
async def live_line(websocket: WebSocket, visitor: SignedIn) -> None:
    hub: Hub = websocket.app.state.hub
    await hub.serve(websocket, visitor.session_id)
