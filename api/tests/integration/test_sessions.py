import hashlib
import re
from typing import Any

import pytest
from browser import CSRF_COOKIE, SESSION_COOKIE, Browser
from fastapi import FastAPI
from helpers import Sql
from signing_in import a_door_without_a_password, come_in

pytestmark = pytest.mark.usefixtures("phone")

SIGNED_OUT = (401, {"code": "signed_out"})


@pytest.fixture
def app(app: FastAPI) -> FastAPI:
    return a_door_without_a_password(app)


async def everything_in_the_database(sql: Sql) -> str:
    tables = await sql("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
    rows = [row for (table,) in tables for row in await sql(f'SELECT t::text FROM "{table}" AS t')]
    return "\n".join(row[0] for row in rows)


async def test_a_session_ends_after_30_minutes_without_a_click(app: FastAPI, sql: Sql) -> None:
    browser = await come_in(app)
    await sql("UPDATE session SET last_active_at = now() - interval '29 minutes'")
    assert (await browser.get("/sessions")).status_code == 200
    # That was a click, so the 30 minutes begin again
    await sql("UPDATE session SET last_active_at = last_active_at - interval '29 minutes'")
    assert (await browser.get("/sessions")).status_code == 200
    await sql("UPDATE session SET last_active_at = now() - interval '31 minutes'")
    answer = await browser.get("/sessions")
    assert (answer.status_code, answer.json()) == SIGNED_OUT


async def test_a_session_ends_after_12_hours_also_with_clicks(app: FastAPI, sql: Sql) -> None:
    browser = await come_in(app)
    ((length,),) = await sql("SELECT (expires_at - created_at)::text FROM session")
    assert length == "12:00:00"
    await sql("UPDATE session SET expires_at = now() + interval '1 minute'")
    assert (await browser.get("/sessions")).status_code == 200
    await sql("UPDATE session SET expires_at = now() - interval '1 second'")
    answer = await browser.get("/sessions")
    assert (answer.status_code, answer.json()) == SIGNED_OUT


async def test_not_every_click_is_written(app: FastAPI, sql: Sql) -> None:
    browser = await come_in(app)
    await sql("UPDATE session SET last_active_at = now() - interval '50 seconds'")
    before = await sql("SELECT last_active_at FROM session")
    assert (await browser.get("/sessions")).status_code == 200
    assert await sql("SELECT last_active_at FROM session") == before


async def test_what_a_page_loads_by_itself_is_no_click(app: FastAPI, sql: Sql) -> None:
    """Each wrong sign-in makes an open page load something. That must not keep its session alive."""
    browser = await come_in(app)
    await sql("UPDATE session SET last_active_at = now() - interval '29 minutes'")
    before = await sql("SELECT last_active_at FROM session")
    assert (await browser.send("GET", "/sessions", headers={"X-No-Click": "1"})).status_code == 200
    assert await sql("SELECT last_active_at FROM session") == before
    # Nothing else counts, so a mistake in the page only makes a session longer as before
    assert (await browser.send("GET", "/sessions", headers={"X-No-Click": "0"})).status_code == 200
    assert await sql("SELECT last_active_at FROM session") != before


@pytest.mark.parametrize("token", ["", "x" * 43, "é", "x" * 5000])
async def test_a_made_up_token_is_nobody(token: str, app: FastAPI) -> None:
    browser = Browser(app)
    browser.cookies = {SESSION_COOKIE: token}
    answer = await browser.send("GET", "/sessions", headers={"Cookie": f"{SESSION_COOKIE}={token}"})
    assert (answer.status_code, answer.json()) == SIGNED_OUT


async def test_the_database_holds_only_the_fingerprint_of_the_token(app: FastAPI, sql: Sql) -> None:
    token = (await come_in(app)).cookies[SESSION_COOKIE]
    assert len(token) == 43  # 256 random bits
    ((token_hash,),) = await sql("SELECT token_hash FROM session")
    assert token_hash == hashlib.sha256(token.encode()).digest()
    assert token not in await everything_in_the_database(sql)


async def test_the_value_for_the_header_is_not_the_fingerprint_and_not_in_the_database(
    app: FastAPI, sql: Sql
) -> None:
    browser = await come_in(app)
    value, token = browser.cookies[CSRF_COOKIE], browser.cookies[SESSION_COOKIE]
    ((token_hash,),) = await sql("SELECT token_hash FROM session")
    assert re.fullmatch("[0-9a-f]{64}", value)
    assert value != token_hash.hex() and value != token
    stored = await everything_in_the_database(sql)
    # The database shows bytes as \\x and then two signs for each byte
    assert token_hash.hex() in stored and value not in stored


@pytest.mark.parametrize("value", ["", "0" * 64, "é", "of another session", "token_hash"])
async def test_writing_needs_the_value_of_this_session(value: str, app: FastAPI, sql: Sql) -> None:
    browser, other = await come_in(app), await come_in(app)
    if value == "of another session":
        value = other.cookies[CSRF_COOKIE]
    if value == "token_hash":
        value = hashlib.sha256(browser.cookies[SESSION_COOKIE].encode()).hexdigest()
    await sql("UPDATE session SET last_active_at = now() - interval '5 minutes'")
    before = await sql("SELECT * FROM session ORDER BY id")
    answer = await browser.send("POST", "/auth/logout", headers={"X-CSRF-Token": value})
    assert (answer.status_code, answer.json()) == (403, {"code": "csrf_failed"})
    assert await sql("SELECT * FROM session ORDER BY id") == before


async def test_reading_does_not_need_it(app: FastAPI) -> None:
    browser = await come_in(app)
    assert (await browser.send("GET", "/sessions", headers={"X-CSRF-Token": ""})).status_code == 200


async def test_after_signing_out_the_old_cookie_is_worth_nothing(app: FastAPI) -> None:
    browser, other = await come_in(app), await come_in(app)
    thief = browser.copy()
    assert (await browser.post("/auth/logout")).status_code == 204
    assert browser.cookies == {}
    answer = await thief.get("/sessions")
    assert (answer.status_code, answer.json()) == SIGNED_OUT
    assert (await other.get("/sessions")).status_code == 200


async def test_the_list_shows_only_open_sessions_and_which_one_is_this(app: FastAPI, sql: Sql) -> None:
    ended, old, other, browser = [await come_in(app) for _ in range(4)]
    await ended.post("/auth/logout")
    await sql(
        "UPDATE session SET expires_at = now() WHERE token_hash = :it",
        it=hashlib.sha256(old.cookies[SESSION_COOKIE].encode()).digest(),
    )
    await sql("UPDATE session SET created_at = created_at - interval '1 hour' WHERE revoked_at IS NULL")
    found = (await browser.get("/sessions")).json()["sessions"]
    assert [one["this_one"] for one in found] == [True, False]
    assert found[0].keys() == {"id", "method", "created_at", "last_active_at", "ip", "this_one"}
    assert [one["ip"] for one in found] == [browser.ip, other.ip]
    assert found[0]["method"] == "password_totp"
    assert [one["this_one"] for one in (await other.get("/sessions")).json()["sessions"]] == [False, True]


# Who may use which route. A new route makes the test fail until somebody has decided about it.
EVERYBODY, SETTING_UP, ANY_SESSION, SIGNED_IN = "everybody", "setting up", "any session", "signed in"
CHOOSING_PASSWORD = "choosing a new password"
WHO_MAY = {
    "GET /healthz": EVERYBODY,
    "GET /setup": EVERYBODY,
    "POST /setup": EVERYBODY,
    "GET /auth/tries": EVERYBODY,
    "POST /security/totp": SETTING_UP,
    "POST /security/totp/confirm": SETTING_UP,
    "POST /auth/password": EVERYBODY,
    "POST /auth/recovery-code": EVERYBODY,
    "PUT /security/password": CHOOSING_PASSWORD,
    "GET /security": SIGNED_IN,
    "GET /sessions": SIGNED_IN,
    "POST /auth/logout": ANY_SESSION,
    "GET /audit": SIGNED_IN,
    "POST /audit/verify": SIGNED_IN,
    "GET /alerts/unseen": SIGNED_IN,
    "PUT /alerts/seen": SIGNED_IN,
    "GET /alerts/channels": SIGNED_IN,
    "GET /alerts/rules": SIGNED_IN,
    "POST /alerts/test": SIGNED_IN,
}
# What the owner can be in the middle of, how the database says it, and what a closed route answers then
STAGES: dict[str, tuple[str, set[str], tuple[int, str]]] = {
    "not signed in": ("", {EVERYBODY}, (401, "signed_out")),
    "in the setup": (
        "UPDATE owner SET setup_finished_at = NULL",
        {EVERYBODY, ANY_SESSION, SETTING_UP},
        (403, "setup_not_finished"),
    ),
    "after the tripwire": (
        "UPDATE owner SET must_change_password = true",
        {EVERYBODY, ANY_SESSION, CHOOSING_PASSWORD},
        (403, "new_password_needed"),
    ),
    "ready": ("", {EVERYBODY, ANY_SESSION, SIGNED_IN}, (403, "step_up_needed")),
}


def routes_of(app: FastAPI) -> set[str]:
    paths: dict[str, dict[str, Any]] = app.openapi()["paths"]
    found = {
        f"{method.upper()} {path.removeprefix('/api/v1')}" for path, one in paths.items() for method in one
    }
    return found - {"POST /let-me-in"}


def test_every_route_is_on_the_list(app: FastAPI) -> None:
    assert routes_of(app) == WHO_MAY.keys()


@pytest.mark.parametrize("stage", STAGES)
async def test_who_may_use_which_route(stage: str, app: FastAPI, sql: Sql) -> None:
    command, may, no = STAGES[stage]
    if command:
        await sql(command)
    for route, who in WHO_MAY.items():
        browser = Browser(app) if stage == "not signed in" else await come_in(app)
        method, path = route.split()
        # Without a body: an open route says 422 if it wants one. The check comes before that
        answer = await browser.send(method, path)
        if who in may:
            assert answer.status_code not in (401, 403), route
        else:
            assert (answer.status_code, answer.json()) == (no[0], {"code": no[1]}), route
