"""What the page asks about the alerts: the bell, the ways to the owner, the switches and the test alert."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from math import ceil
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from audit_log import whole_log, write
from browser import Browser
from fakes.clock import WorkerClock
from fakes.mail_server import FakeMailServer
from fastapi import FastAPI
from helpers import EMAIL, Sql, happens
from httpx2 import Response
from pydantic import SecretStr
from signing_in import a_door_without_a_password, at_the_same_moment, come_in
from sqlalchemy.ext.asyncio import AsyncEngine

from enclave.alerts.mail import MailServer
from enclave.alerts.sending import SendingParts, Sent, deliver_alerts
from enclave.events import Kind

pytestmark = pytest.mark.usefixtures("phone")

MINUTE, HOUR = timedelta(minutes=1), timedelta(hours=1)


@pytest.fixture
async def browser(app: FastAPI) -> Browser:
    """Signed in, and the log is still empty."""
    return await come_in(a_door_without_a_password(app))


@pytest.fixture
async def post(app: FastAPI) -> AsyncIterator[SendingParts]:
    async with FakeMailServer() as server:
        way = MailServer(SecretStr(f"smtp://127.0.0.1:{server.port}"))
        yield SendingParts(app.state.sessions, way, ZoneInfo("Asia/Colombo"), WorkerClock())


async def ask(browser: Browser, path: str) -> dict[str, Any]:
    answer = await browser.get(path)
    assert answer.status_code == 200
    body: dict[str, Any] = answer.json()
    return body


# The bell


async def saw(browser: Browser, up_to: object) -> int:
    return (await browser.put("/alerts/seen", {"up_to": up_to})).status_code


async def test_the_bell_counts_the_alerts_that_the_owner_has_not_seen(app: FastAPI, browser: Browser) -> None:
    assert await ask(browser, "/alerts/unseen") == {"count": 0, "newest": None}
    for kind in (Kind.SIGNED_IN, Kind.SIGN_IN_REFUSED, Kind.SIGNED_OUT):
        await happens(app, kind)
    # Signing out is no alert
    assert await ask(browser, "/alerts/unseen") == {"count": 2, "newest": 2}
    assert await saw(browser, 1) == 204
    assert await ask(browser, "/alerts/unseen") == {"count": 1, "newest": 2}
    assert await saw(browser, 2) == 204
    # Also on another device
    assert await ask(await come_in(app), "/alerts/unseen") == {"count": 0, "newest": 2}
    await happens(app, Kind.TEST_ALERT)
    assert await ask(browser, "/alerts/unseen") == {"count": 1, "newest": 4}


async def test_what_was_seen_stays_seen(app: FastAPI, browser: Browser) -> None:
    for _ in range(2):
        await happens(app, Kind.TEST_ALERT)
    for up_to in (2, 1, 0):
        assert await saw(browser, up_to) == 204
        assert (await ask(browser, "/alerts/unseen"))["count"] == 0


async def test_nobody_can_hide_an_alert_that_comes_later(app: FastAPI, browser: Browser) -> None:
    await happens(app, Kind.TEST_ALERT)
    assert await saw(browser, 2**63 - 1) == 204
    await happens(app, Kind.TRIPWIRE_FIRED)
    assert await ask(browser, "/alerts/unseen") == {"count": 1, "newest": 2}


@pytest.mark.parametrize("up_to", [-1, 2**63, "text", 1.5, None])
async def test_what_is_no_number_of_an_entry_is_refused(up_to: object, browser: Browser) -> None:
    assert await saw(browser, up_to) == 422


# The ways to the owner, and the switches


async def test_the_page_sees_how_the_email_works(
    app: FastAPI, browser: Browser, post: SendingParts, sql: Sql
) -> None:
    empty = {"kind": "email", "address": EMAIL, "enabled": True, "verified_at": None}
    empty |= {"waiting": 0, "last_sent_at": None}
    assert await ask(browser, "/alerts/channels") == {"channels": [empty]}
    for _ in range(2):
        await happens(app, Kind.TEST_ALERT)
    assert await ask(browser, "/alerts/channels") == {"channels": [empty | {"waiting": 2}]}
    assert await deliver_alerts(post) == Sent(delivered=2, failed=0)
    ((verified_at, last_sent_at),) = await sql(
        "SELECT verified_at, (SELECT max(delivered_at) FROM alert_delivery) FROM alert_channel"
    )
    (channel,) = (await ask(browser, "/alerts/channels"))["channels"]
    assert channel["waiting"] == 0
    assert datetime.fromisoformat(channel["verified_at"]) == verified_at
    assert datetime.fromisoformat(channel["last_sent_at"]) == last_sent_at
    await sql("UPDATE alert_channel SET enabled = false")
    (channel,) = (await ask(browser, "/alerts/channels"))["channels"]
    assert channel["enabled"] is False


async def test_the_page_sees_how_the_switches_stand(browser: Browser, sql: Sql) -> None:
    on = [{"name": "sign_in", "enabled": True}, {"name": "sign_in_failed", "enabled": True}]
    assert await ask(browser, "/alerts/rules") == {"rules": on}
    await sql("UPDATE alert_rule SET enabled = false WHERE name = 'sign_in'")
    assert await ask(browser, "/alerts/rules") == {"rules": [on[0] | {"enabled": False}, on[1]]}


# "Alerted" in the log


async def test_the_log_says_which_alert_waits_and_which_one_went_out(
    app: FastAPI, browser: Browser, post: SendingParts, sql: Sql
) -> None:
    async def alerts() -> list[str | None]:
        return [entry["alert"] for entry in reversed((await ask(browser, "/audit"))["entries"])]

    await happens(app, Kind.SIGNED_OUT)
    await happens(app, Kind.TEST_ALERT)
    assert await alerts() == [None, "waiting"]
    await deliver_alerts(post)
    for _ in range(3):
        await happens(app, Kind.SIGN_IN_REFUSED)
    assert await alerts() == [None, "sent", *["waiting"] * 3]
    # One email tells all three
    assert await deliver_alerts(post) == Sent(delivered=1, failed=0)
    assert await alerts() == [None, *["sent"] * 4]
    # An alert while no way to the owner is on: nothing waits, and nothing went out
    await sql("UPDATE alert_channel SET enabled = false")
    await happens(app, Kind.TEST_ALERT)
    assert await alerts() == [None, *["sent"] * 4, None]


# The test alert


async def send_a_test(browser: Browser) -> Response:
    return await browser.post("/alerts/test")


async def test_a_test_alert_goes_the_same_way_as_a_real_one(
    browser: Browser, post: SendingParts, sql: Sql
) -> None:
    answer = await send_a_test(browser)
    assert (answer.status_code, answer.content) == (202, b"")
    (entry,) = await whole_log(sql)
    assert (entry.kind, entry.actor, entry.details) == ("test_alert", "owner", {})
    assert await deliver_alerts(post) == Sent(delivered=1, failed=0)


async def test_two_at_the_same_moment_are_one(browser: Browser, migrator: AsyncEngine, sql: Sql) -> None:
    answers = await at_the_same_moment(migrator, send_a_test(browser), send_a_test(browser))
    sent, refused = sorted(answers, key=lambda answer: answer.status_code)
    assert (sent.status_code, refused.status_code) == (202, 429)
    # The minute counts from the first one, and not from the moment when this request began
    assert int(refused.headers["Retry-After"]) <= 60
    assert len(await whole_log(sql)) == 1


@pytest.mark.parametrize(
    ("earlier", "wait"),
    [
        ([timedelta(seconds=40)], timedelta(seconds=20)),
        ([timedelta(seconds=61)], None),
        # Ten a day, and the oldest of them is over in ten minutes
        ([24 * HOUR - 10 * MINUTE - number * HOUR for number in range(10)], 10 * MINUTE),
        # Both limits hold: the longer wait counts
        ([*(24 * HOUR - 10 * MINUTE - number * HOUR for number in range(9)), MINUTE / 2], 10 * MINUTE),
        ([24 * HOUR + MINUTE - number * HOUR for number in range(10)], None),
        ([25 * HOUR, *(20 * HOUR - number * HOUR for number in range(9))], None),
        # The clock of the PC was wrong. That must not stop the next test for a year
        ([timedelta(days=-365)] * 10, None),
    ],
    ids=[
        "40 seconds ago",
        "a minute ago",
        "ten today",
        "ten today and one just now",
        "ten since yesterday",
        "nine today",
        "in the future",
    ],
)
async def test_one_a_minute_and_ten_a_day(
    earlier: list[timedelta], wait: timedelta | None, browser: Browser, migrator: AsyncEngine, sql: Sql
) -> None:
    now = datetime.now(UTC)
    await write(migrator, [(now - ago, Kind.TEST_ALERT) for ago in earlier])
    answer = await send_a_test(browser)
    if wait is None:
        assert answer.status_code == 202
    else:
        assert (answer.status_code, answer.json()) == (429, {"code": "too_many_tests"})
        # Rounded up: who comes back after exactly this time must not be too early
        since = datetime.now(UTC) - now
        assert ceil((wait - since).total_seconds()) <= int(answer.headers["Retry-After"])
        assert int(answer.headers["Retry-After"]) <= ceil(wait.total_seconds())
    assert len(await whole_log(sql)) == len(earlier) + (wait is None)


async def test_only_test_alerts_count(browser: Browser, migrator: AsyncEngine) -> None:
    now = datetime.now(UTC)
    await write(migrator, [(now - number * MINUTE, Kind.JOB_FAILED) for number in range(12, 0, -1)])
    assert (await send_a_test(browser)).status_code == 202
