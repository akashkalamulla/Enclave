"""Starts the sending of the alerts, and writes down when it does not work (D38)."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession

from enclave.alerts.sending import SendingParts, deliver_alerts, most_tries
from enclave.jobs import JobName, TimedJob, lock_job, note_failure, note_success
from enclave.loops import start_every

# Nobody wakes it up when Redis is off, or when an email is due only later
LOOK_SECONDS = 5


class Postman:
    def __init__(self, parts: SendingParts) -> None:
        self._parts = parts
        self._wake_up = asyncio.Event()
        # So many looks broke, one after another
        self._broken_looks = 0

    async def look_now(self) -> None:
        """There is something new. This does not wait until it is sent."""
        self._wake_up.set()

    async def run(self) -> None:
        """Send what is due, again and again. It ends only when it is cancelled."""
        await start_every(LOOK_SECONDS, f"{JobName.DELIVER_ALERTS}_failed", self._send, self._wake_up)

    async def _send(self) -> None:
        try:
            sent = await deliver_alerts(self._parts)
        except Exception:
            self._broken_looks += 1
            # Taken before this look has to wait. A good one can overtake it, and sets the count back to 0
            in_a_row = self._broken_looks
            async with self._note() as (session, job):
                # A bug with one email breaks only the looks that try it, and the ones in between are
                # fine. So the tries of this email count too
                await note_failure(session, job, max(in_a_row, await most_tries(session)))
            raise
        self._broken_looks = 0
        if not sent.failed and not sent.delivered:
            return
        async with self._note() as (session, job):
            tries = await most_tries(session)
            if sent.failed:
                # In a row means here: the same email. Two that fail at the same moment are no row
                await note_failure(session, job, tries)
            elif not tries:
                # Only when no email is left that did not get out. Otherwise one that the mail server
                # always refuses would make a new alert each time when another one gets out
                note_success(job)

    @asynccontextmanager
    async def _note(self) -> AsyncIterator[tuple[AsyncSession, TimedJob]]:
        """Sending is not a timed job, but when it fails, the owner hears about it in the same way."""
        async with self._parts.sessions.begin() as session:
            yield session, await lock_job(session, JobName.DELIVER_ALERTS)
