"""Which entry of the log is an alert, and that both are saved together or not at all (D38)."""

import asyncio

import pytest
from browser import Browser
from fakes.phone import Clock, Phone
from fastapi import FastAPI
from helpers import EMAIL, PASSWORD, Sql
from signing_in import DONE, NO, sign_in
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine

from enclave.events import Actor, Kind, record_event

# What the owner decided about each kind. A new kind makes a test fail until it stands here too
NEVER = {"setup_started", "signed_out"}
ALWAYS = {
    "authenticator_added",
    "password_changed",
    "recovery_code_used",
    "tripwire_fired",
    "app_codes_closed",
    "test_alert",
    "job_failed",
}
SWITCH = {
    "signed_in": "sign_in",
    "sign_in_refused": "sign_in_failed",
    "address_locked": "sign_in_failed",
    "address_blocked": "sign_in_failed",
    "many_addresses": "sign_in_failed",
}


async def save(app: FastAPI, *kinds: Kind) -> None:
    """Each one in its own request."""
    for kind in kinds:
        async with app.state.sessions.begin() as session:
            await record_event(session, kind, Actor.OWNER, None)


async def alerts(sql: Sql) -> list[tuple[int, str | None]]:
    """The number of each alert, and the channel that it goes out through. None: through no channel."""
    rows = await sql(
        """
        SELECT alert.audit_seq, alert_channel.kind FROM alert
        LEFT JOIN alert_delivery ON alert_delivery.audit_seq = alert.audit_seq
        LEFT JOIN alert_channel ON alert_channel.id = alert_delivery.channel_id
        ORDER BY 1, 2
        """
    )
    return [(number, channel) for number, channel in rows]


def test_somebody_has_decided_about_every_kind() -> None:
    assert set(Kind) == NEVER | ALWAYS | set(SWITCH)


@pytest.mark.usefixtures("phone")
@pytest.mark.parametrize("on", [True, False], ids=["switches on", "switches off"])
@pytest.mark.parametrize("kind", Kind)
async def test_which_entry_is_an_alert(kind: Kind, on: bool, app: FastAPI, sql: Sql) -> None:
    await sql("UPDATE alert_rule SET enabled = :on", on=on)
    await save(app, kind)
    told = kind in ALWAYS or (on and kind in SWITCH)
    assert await alerts(sql) == ([(1, "email")] if told else [])


@pytest.mark.usefixtures("phone")
@pytest.mark.parametrize("switch", sorted(set(SWITCH.values())))
async def test_each_switch_is_only_for_its_own_kinds(switch: str, app: FastAPI, sql: Sql) -> None:
    await sql("UPDATE alert_rule SET enabled = (name = :switch)", switch=switch)
    await save(app, *(kind for kind in Kind if kind in SWITCH))
    told = await sql("SELECT kind FROM alert JOIN audit_event ON seq = audit_seq ORDER BY seq")
    assert told == [(kind,) for kind in Kind if SWITCH.get(kind) == switch]


@pytest.mark.usefixtures("phone")
async def test_an_alert_has_the_number_of_its_entry_and_nobody_has_tried_it_yet(
    app: FastAPI, sql: Sql
) -> None:
    await save(app, Kind.SIGNED_OUT, Kind.TRIPWIRE_FIRED, Kind.SIGNED_OUT, Kind.PASSWORD_CHANGED)
    assert await alerts(sql) == [(2, "email"), (4, "email")]
    assert (
        await sql("SELECT attempts, next_try_at, delivered_at, sent_as, latency_ms FROM alert_delivery")
        == [(0, None, None, None, None)] * 2
    )


@pytest.mark.usefixtures("phone")
async def test_it_goes_out_through_each_channel_that_is_on(app: FastAPI, sql: Sql) -> None:
    await sql("INSERT INTO alert_channel (kind, enabled) VALUES ('another', true), ('switched_off', false)")
    await save(app, Kind.TRIPWIRE_FIRED)
    await sql("UPDATE alert_channel SET enabled = false")
    await save(app, Kind.TRIPWIRE_FIRED)
    # Without any channel it is still an alert: the bell on the page shows it
    assert await alerts(sql) == [(1, "another"), (1, "email"), (2, None)]


async def test_the_first_alert_says_that_the_setup_is_finished(app: FastAPI, clock: Clock, sql: Sql) -> None:
    """Until then everybody can type an address, so nobody may get an email."""
    browser = Browser(app)
    await browser.post("/setup", {"email": EMAIL, "password": PASSWORD})
    assert await sign_in(Browser(app), "123456") == NO
    phone = Phone((await browser.post("/security/totp")).json()["key"], clock)
    await browser.post("/security/totp/confirm", {"code": phone.wrong_code()})
    assert await alerts(sql) == []
    answer = await browser.post("/security/totp/confirm", {"code": phone.code()})
    assert answer.status_code == 200
    assert await sql("SELECT kind FROM audit_event ORDER BY seq") == [
        ("setup_started",),
        ("sign_in_refused",),
        ("authenticator_added",),
    ]
    assert await alerts(sql) == [(3, "email")]


# Together or not at all


@pytest.mark.usefixtures("phone")
async def test_what_is_undone_leaves_no_alert(app: FastAPI, sql: Sql) -> None:
    async with app.state.sessions() as session:
        await record_event(session, Kind.TRIPWIRE_FIRED, Actor.UNKNOWN, None)
        await session.rollback()
    assert await alerts(sql) == []


async def test_when_the_alert_can_not_be_saved_nobody_gets_in(app: FastAPI, phone: Phone, sql: Sql) -> None:
    # The next entry has the number 1. So the database refuses its alert
    await sql("INSERT INTO alert VALUES (1)")
    answer = await Browser(app).post(
        "/auth/password", {"email": EMAIL, "password": PASSWORD, "code": phone.code()}
    )
    assert (answer.status_code, answer.json()["code"]) == (500, "internal_error")
    assert "set-cookie" not in answer.headers
    assert await sql("SELECT seq FROM audit_event") == await sql("SELECT id FROM session") == []
    assert await alerts(sql) == [(1, None)]


@pytest.mark.usefixtures("phone")
@pytest.mark.parametrize("half", ["delivered_at = now()", "sent_as = 1", "latency_ms = 1"])
async def test_what_is_delivered_says_everything_about_it(half: str, app: FastAPI, sql: Sql) -> None:
    """Feature 17 counts on it: which email it was, and how long it took."""
    await save(app, Kind.TRIPWIRE_FIRED)
    with pytest.raises(IntegrityError, match="alert_delivery_delivered_check"):
        await sql(f"UPDATE alert_delivery SET {half}")
    await sql("UPDATE alert_delivery SET delivered_at = now(), sent_as = 1, latency_ms = 1")


# What nobody may notice


@pytest.mark.usefixtures("phone")
async def test_every_kind_is_the_same_work_for_the_database(app: FastAPI, commands: list[str]) -> None:
    work = set()
    for kind in Kind:
        commands.clear()
        await save(app, kind)
        work.add(tuple(commands))
    # Lock the log, add the entry with its alert, and write down which entry is the newest
    assert len(work) == 1 and len(work.pop()) == 3


async def test_a_sign_in_does_not_wait_while_the_worker_chooses(
    app: FastAPI, phone: Phone, migrator: AsyncEngine
) -> None:
    async with migrator.begin() as worker:
        await worker.execute(text("SELECT 1 FROM alert_channel FOR NO KEY UPDATE"))
        async with asyncio.timeout(3):
            assert await sign_in(Browser(app), phone.code()) == DONE
