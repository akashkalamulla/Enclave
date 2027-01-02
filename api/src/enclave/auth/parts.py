"""What the routes of this folder need from the server, each part with its type."""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends
from fastapi.requests import HTTPConnection
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from enclave.auth.counting_line import CountingLine
from enclave.auth.passwords import Passwords
from enclave.server_key import ServerKey


class Parts:
    def __init__(self, connection: HTTPConnection) -> None:
        state = connection.app.state
        self.counting_line: CountingLine = state.counting_line
        self.passwords: Passwords = state.passwords
        self.server_key: ServerKey = state.server_key
        # The seconds since 1970. Only for the codes of the app: the times of a session come from the database
        self.clock: Callable[[], float] = state.clock
        # For a look into the database that must be over before a slow calculation begins.
        # What a request writes goes through DbSession
        self.sessions: async_sessionmaker[AsyncSession] = state.sessions


ServerParts = Annotated[Parts, Depends()]
