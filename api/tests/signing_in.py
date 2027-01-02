"""Steps that the tests of signing in share."""

import asyncio
from collections.abc import Coroutine
from typing import Any

from browser import Browser
from fastapi import FastAPI, Response
from helpers import EMAIL, PASSWORD, Sql
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from enclave.auth.sessions import AuthMethod, start_session
from enclave.db import DbSession
from enclave.ip import VisitorIp

# The status and the body
type Answer = tuple[int, dict[str, Any]]


def no(left: int, lock: int = 900) -> Answer:
    """A wrong try. This address has so many left, and then it is locked for so many seconds."""
    return 401, {"code": "wrong_sign_in", "tries_left": left, "lock_seconds": lock}


# The first wrong try of an address. Each new `Browser` has one of its own
NO = no(4)
BUSY: Answer = (503, {"code": "busy"})
DONE: Answer = (200, {"next": "done"})
NEW_PASSWORD: Answer = (200, {"next": "new_password"})


async def sign_in(browser: Browser, code: str, *, email: str = EMAIL, password: str = PASSWORD) -> Answer:
    """With a code from the app."""
    answer = await browser.post("/auth/password", {"email": email, "password": password, "code": code})
    return answer.status_code, answer.json()


async def recover(browser: Browser, code: str, *, email: str = EMAIL, password: str = PASSWORD) -> Answer:
    """With a recovery code."""
    answer = await browser.post(
        "/auth/recovery-code", {"email": email, "password": password, "recovery_code": code}
    )
    return answer.status_code, answer.json()


def is_locked(answer: Answer, seconds: int = 900) -> bool:
    """The address has no try left, and has to wait for about so long. A slow PC needs a moment to answer."""
    status, body = answer
    return (status, body["code"], body.get("tries_left")) == (423, "locked", 0) and (
        seconds - 30 < body["lock_seconds"] <= seconds
    )


async def one_try_left(sql: Sql, ip: str) -> None:
    """This address has made four mistakes already."""
    await sql("INSERT INTO ip_lockout (ip, tries, last_try_at) VALUES (:ip, 4, now())", ip=ip)


async def tries_left(app: FastAPI, ip: str) -> int:
    """What the page hears, before or after a try."""
    left: int = (await Browser(app, ip).get("/auth/tries")).json()["tries_left"]
    return left


def a_door_without_a_password(app: FastAPI) -> FastAPI:
    """The same server, with a door that no real one has. Who comes in leaves no entry in the log."""

    @app.post("/api/v1/let-me-in")
    async def let_me_in(ip: VisitorIp, session: DbSession, response: Response) -> None:
        await start_session(session, response, AuthMethod.APP_CODE, ip)

    return app


async def come_in(app: FastAPI) -> Browser:
    """Through that door. A new browser with a session of its own."""
    browser = Browser(app)
    assert (await browser.post("/let-me-in")).status_code == 200
    return browser


async def is_in(browser: Browser) -> bool:
    return (await browser.get("/sessions")).status_code == 200


async def is_signed_out(browser: Browser) -> bool:
    """More than "not in": after the tripwire an open session gets a 403 here, and can set a new password."""
    return (await browser.get("/sessions")).status_code == 401


async def counted(sql: Sql) -> tuple[int, bool]:
    """The wrong codes in a row, and if the tripwire has fired."""
    ((wrong_codes, must_change),) = await sql("SELECT wrong_codes, must_change_password FROM owner")
    return wrong_codes, must_change


async def wrong_codes_before(sql: Sql, *hours_ago: float) -> None:
    """So many wrong codes have come with the right password already, the oldest one first."""
    await sql(
        "UPDATE owner SET wrong_code_times = ARRAY(SELECT now() - make_interval(secs => 3600 * hours)"
        " FROM unnest(CAST(:hours_ago AS double precision[])) AS hours)",
        hours_ago=hours_ago,
    )


async def no_place_left(sql: Sql) -> None:
    """Twenty other addresses have just got an entry of their own in the log."""
    await sql(
        "INSERT INTO logged_ip (ip, own_entry_at, seen_at)"
        " SELECT '192.0.2.' || number, now(), now() FROM generate_series(1, 20) AS number"
    )


async def reasons(sql: Sql) -> dict[str | None, int]:
    """How many tries were refused for which reason. None: they were not."""
    return dict(await sql("SELECT reason, sum(tries) FROM login_attempt GROUP BY reason"))


async def at_the_same_moment[T](
    migrator: AsyncEngine,
    *requests: Coroutine[Any, Any, T],
    wait_for: str = "SELECT 1 FROM owner FOR UPDATE",
    meanwhile: str | None = None,
) -> list[T]:
    """Send these requests, and let them all wait for one row, normally the owner's. Then they go on together.

    `meanwhile` is a command of somebody else, just before that. Without the waiting, the requests
    would meet only by luck, and a missing lock would stay hidden on most days.
    """
    async with migrator.begin() as somebody_else:
        await somebody_else.execute(text(wait_for))
        sent = [asyncio.create_task(request) for request in requests]
        async with asyncio.timeout(10):
            # PostgreSQL calls nobody when a request begins to wait, so we have to ask again and again
            while await _waiting(somebody_else) < len(sent):  # noqa: ASYNC110
                await asyncio.sleep(0.01)
        if meanwhile:
            await somebody_else.execute(text(meanwhile))
    return await asyncio.gather(*sent)


async def _waiting(connection: AsyncConnection) -> int:
    return await connection.scalar(text("SELECT count(*) FROM pg_locks WHERE NOT granted")) or 0
