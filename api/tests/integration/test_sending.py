"""From the entry in the log to the mailbox: nothing gets lost, and fast tries make only one email (D38)."""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

import database
import pytest
from fakes.clock import WorkerClock
from fakes.door import Door
from fakes.mail_server import Does, FakeMailServer
from fastapi import FastAPI
from helpers import EMAIL, SETTINGS, Sql
from pydantic import SecretStr
from signing_in import at_the_same_moment
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from enclave.alerts import mail, sending
from enclave.alerts.mail import MailServer
from enclave.alerts.sending import SendingParts, Sent, deliver_alerts
from enclave.auth.sessions import AuthMethod
from enclave.auth.sign_in import Mistake
from enclave.db import make_engine
from enclave.events import Actor, Kind, record_event
from enclave.jobs import JobName
from enclave.logs import configure_logging

MINUTE = timedelta(minutes=1)
NOTHING = Sent(delivered=0, failed=0)

WRONG_PASSWORD = "Wrong sign-in"
RIGHT_PASSWORD = "Your right password, with a wrong code"
TRIPWIRE = "Somebody has your password"
LOCKED = "An address was locked"
CODES_REFUSED = "Codes from your app are refused"


@dataclass
class World:
    """Everything from the entry to the mailbox."""

    parts: SendingParts
    server: FakeMailServer
    clock: WorkerClock

    async def happens(self, kind: Kind, *, ip: str | None = None, **details: StrEnum | int) -> None:
        async with self.parts.sessions.begin() as session:
            await record_event(session, kind, Actor.UNKNOWN, ip, **details)

    async def tries(self, reason: Mistake) -> None:
        """Somebody tries to sign in."""
        await self.happens(Kind.SIGN_IN_REFUSED, method=AuthMethod.APP_CODE, reason=reason)

    async def fifth_try(self, reason: Mistake) -> None:
        """And this one locks the address."""
        await self.happens(Kind.ADDRESS_LOCKED, method=AuthMethod.APP_CODE, reason=reason, locked_minutes=15)

    async def run(self) -> Sent:
        return await deliver_alerts(self.parts)


@pytest.fixture
async def world(app: FastAPI, phone: object) -> AsyncIterator[World]:
    """The owner has finished the setup. Nothing has happened yet."""
    clock = WorkerClock()
    async with FakeMailServer() as server:
        way = MailServer(SecretStr(f"smtp://127.0.0.1:{server.port}"))
        yield World(SendingParts(app.state.sessions, way, ZoneInfo("Asia/Colombo"), clock), server, clock)


@pytest.fixture
def impatient(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mail, "ANSWER_SECONDS", 0.2)


# A good day


@pytest.mark.parametrize("late", [timedelta(seconds=90), timedelta(days=60)], ids=str)
async def test_an_alert_arrives_and_that_is_noted(late: timedelta, world: World, sql: Sql) -> None:
    await world.happens(Kind.TEST_ALERT)
    world.clock.forward(late)
    assert await world.run() == Sent(delivered=1, failed=0)
    (email,) = world.server.received
    assert (email["To"], email["Subject"]) == (EMAIL, "Test alert")
    ((attempts, delivered_at, sent_as, latency_ms),) = await sql(
        "SELECT attempts, delivered_at, sent_as, latency_ms FROM alert_delivery"
    )
    assert (attempts, sent_as) == (1, 1)
    assert timedelta() <= world.clock() - delivered_at < MINUTE
    assert late <= timedelta(milliseconds=latency_ms) < late + MINUTE
    # And never again
    world.clock.forward(timedelta(days=1))
    assert await world.run() == NOTHING


async def test_when_nothing_is_due_nobody_asks_the_mail_server(world: World) -> None:
    assert await world.run() == NOTHING
    await world.happens(Kind.SIGNED_OUT)
    assert await world.run() == NOTHING
    assert world.server.connections == 0


async def test_the_first_email_that_arrives_proves_the_way(world: World, sql: Sql) -> None:
    await world.happens(Kind.AUTHENTICATOR_ADDED)
    world.server.does = Does.REFUSES_IT
    await world.run()
    assert await sql("SELECT verified_at FROM alert_channel") == [(None,)]
    world.server.does = Does.TAKES_IT
    world.clock.forward(MINUTE)
    await world.run()
    ((verified_at,),) = await sql("SELECT verified_at FROM alert_channel")
    assert timedelta() <= world.clock() - verified_at < MINUTE
    await world.happens(Kind.TEST_ALERT)
    world.clock.forward(MINUTE)
    await world.run()
    assert await sql("SELECT verified_at FROM alert_channel") == [(verified_at,)]


async def test_one_run_sends_20_emails_and_the_tripwire_first(world: World) -> None:
    for _ in range(20):
        await world.happens(Kind.SIGNED_IN)
    await world.happens(Kind.TRIPWIRE_FIRED)
    assert await world.run() == Sent(delivered=20, failed=0)
    assert world.server.subjects == [TRIPWIRE, *["New sign-in"] * 19]
    assert world.server.connections == 1
    assert await world.run() == Sent(delivered=1, failed=0)


async def test_what_was_saved_while_the_email_was_on_goes_out(world: World, sql: Sql) -> None:
    """Otherwise a thief could switch it off, and the alert about that would stay here."""
    await world.happens(Kind.PASSWORD_CHANGED)
    await sql("UPDATE alert_channel SET enabled = false")
    assert await world.run() == Sent(delivered=1, failed=0)


# Wrong sign-ins are collected


async def test_fast_tries_and_a_slow_mail_server_make_one_email(world: World, sql: Sql) -> None:
    """11 tries, and a run for each one. But the first email is on its way until the last try is over."""
    world.server.does_with[WRONG_PASSWORD] = Does.HOLDS_IT
    await world.tries(Mistake.WRONG_PASSWORD)
    slow = asyncio.create_task(world.run())
    await world.server.holds_one.wait()
    for _ in range(10):
        await world.tries(Mistake.WRONG_PASSWORD)
        assert await world.run() == NOTHING
    world.server.go_on()
    assert await slow == Sent(delivered=1, failed=0)

    world.clock.forward(14 * MINUTE)
    assert await world.run() == NOTHING
    world.clock.forward(MINUTE)
    assert await world.run() == Sent(delivered=1, failed=0)
    assert world.server.subjects == [WRONG_PASSWORD, "10 wrong sign-ins"]
    # So feature 17 can count emails, and not only entries
    sent_as = [row[0] for row in await sql("SELECT sent_as FROM alert_delivery ORDER BY audit_seq")]
    assert sent_as == [1, *[2] * 10]


async def test_the_first_try_with_the_right_password_does_not_wait(world: World) -> None:
    """Also not behind wrong passwords. Both kinds have 15 minutes of their own."""
    await world.tries(Mistake.WRONG_PASSWORD)
    assert await world.run() == Sent(delivered=1, failed=0)
    for _ in range(3):
        await world.tries(Mistake.WRONG_PASSWORD)
    await world.tries(Mistake.WRONG_CODE)
    assert await world.run() == Sent(delivered=1, failed=0)
    await world.tries(Mistake.USED_CODE)
    await world.tries(Mistake.WRONG_EMAIL)
    assert await world.run() == NOTHING
    world.clock.forward(15 * MINUTE)
    assert await world.run() == Sent(delivered=2, failed=0)
    assert world.server.subjects == [WRONG_PASSWORD, RIGHT_PASSWORD, "4 wrong sign-ins", RIGHT_PASSWORD]


async def test_locks_share_15_minutes_and_hold_nobody_else_back(world: World) -> None:
    await world.fifth_try(Mistake.WRONG_PASSWORD)
    assert await world.run() == Sent(delivered=1, failed=0)
    await world.fifth_try(Mistake.WRONG_PASSWORD)
    await world.fifth_try(Mistake.WRONG_EMAIL)
    await world.happens(Kind.ADDRESS_BLOCKED, method=AuthMethod.APP_CODE)
    await world.tries(Mistake.WRONG_PASSWORD)
    # With the right password, a lock does not wait for the other locks
    await world.fifth_try(Mistake.WRONG_CODE)
    assert await world.run() == Sent(delivered=2, failed=0)
    world.clock.forward(14 * MINUTE)
    assert await world.run() == NOTHING
    world.clock.forward(MINUTE)
    assert await world.run() == Sent(delivered=1, failed=0)
    assert world.server.subjects == [LOCKED, WRONG_PASSWORD, RIGHT_PASSWORD, "Addresses were locked 2 times"]


async def test_the_tripwire_overtakes_a_slow_email(world: World) -> None:
    world.server.does_with[WRONG_PASSWORD] = Does.HOLDS_IT
    await world.tries(Mistake.WRONG_PASSWORD)
    slow = asyncio.create_task(world.run())
    await world.server.holds_one.wait()
    await world.happens(Kind.TRIPWIRE_FIRED)
    assert await world.run() == Sent(delivered=1, failed=0)
    world.server.go_on()
    await slow
    assert world.server.subjects == [TRIPWIRE, WRONG_PASSWORD]


async def test_the_delay_of_collected_ones_counts_from_the_end_of_the_15_minutes(
    world: World, sql: Sql
) -> None:
    await world.tries(Mistake.WRONG_PASSWORD)
    await world.run()
    await world.tries(Mistake.WRONG_PASSWORD)
    world.clock.forward(20 * MINUTE)
    await world.run()
    ((latency_ms,),) = await sql("SELECT latency_ms FROM alert_delivery WHERE audit_seq = 2")
    assert 5 * MINUTE <= timedelta(milliseconds=latency_ms) < 6 * MINUTE


async def test_the_15_minutes_also_count_after_the_clock_was_set_back(world: World, sql: Sql) -> None:
    """The entries are then from a later time than the last email."""
    world.clock.forward(-60 * MINUTE)
    await world.tries(Mistake.WRONG_PASSWORD)
    assert await world.run() == Sent(delivered=1, failed=0)
    # Not earlier than it happened
    assert await sql("SELECT latency_ms FROM alert_delivery") == [(0,)]
    await world.tries(Mistake.WRONG_PASSWORD)
    assert await world.run() == NOTHING


async def test_too_many_wrong_passwords_hide_nothing_that_matters_more(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sending, "MOST_WAITING", 6)
    for _ in range(5):
        await world.tries(Mistake.WRONG_PASSWORD)
        await world.happens(Kind.ADDRESS_BLOCKED, method=AuthMethod.APP_CODE)
    await world.tries(Mistake.WRONG_CODE)
    await world.happens(Kind.APP_CODES_CLOSED, method=AuthMethod.APP_CODE, reason=Mistake.WRONG_CODE)
    await world.happens(Kind.PASSWORD_CHANGED)
    await world.happens(Kind.TRIPWIRE_FIRED)
    assert await world.run() == Sent(delivered=6, failed=0)
    assert world.server.subjects == [
        TRIPWIRE,
        "Codes from your app were refused",
        WRONG_PASSWORD,
        "A locked address tried again",
        RIGHT_PASSWORD,
        "Your password was changed",
    ]


# A bad day


async def test_who_is_killed_before_the_note_sends_it_again_with_the_same_number(world: World) -> None:
    await world.happens(Kind.TEST_ALERT)
    world.server.does = Does.TAKES_IT_AND_SAYS_NOTHING
    killed = asyncio.create_task(world.run())
    await world.server.took_one.wait()
    killed.cancel()
    with pytest.raises(asyncio.CancelledError):
        await killed
    world.server.does = Does.TAKES_IT
    assert await world.run() == NOTHING
    world.clock.forward(MINUTE)
    assert await world.run() == Sent(delivered=1, failed=0)
    first, second = world.server.received
    assert first["Message-ID"] == second["Message-ID"]


async def test_without_the_database_an_email_counts_as_not_sent(world: World) -> None:
    async with Door("postgres", 5432) as door:
        engine = make_engine(database.address("db_app_url", host="127.0.0.1", port=door.port))
        parts = replace(world.parts, sessions=async_sessionmaker(engine))
        await world.happens(Kind.TEST_ALERT)
        world.server.does = Does.HOLDS_IT
        run = asyncio.create_task(deliver_alerts(parts))
        await world.server.holds_one.wait()
        await door.shut()
        world.server.go_on()
        # Not hidden: who has started the run must know that it broke
        with pytest.raises((SQLAlchemyError, OSError)):
            await run
        await door.open()
        world.clock.forward(MINUTE)
        assert await deliver_alerts(parts) == Sent(delivered=1, failed=0)
        await engine.dispose()


async def test_two_runs_at_the_same_moment_send_one_email(world: World, migrator: AsyncEngine) -> None:
    await world.happens(Kind.TEST_ALERT)
    both = await at_the_same_moment(
        migrator, world.run(), world.run(), wait_for="SELECT 1 FROM alert_channel FOR NO KEY UPDATE"
    )
    assert sorted(both) == [NOTHING, Sent(delivered=1, failed=0)]
    assert world.server.subjects == ["Test alert"]


async def test_a_run_and_a_sign_in_do_not_wait_for_each_other(world: World) -> None:
    await world.happens(Kind.TEST_ALERT)
    async with world.parts.sessions.begin() as sign_in, asyncio.timeout(5):
        # It has written everything, but it is not saved yet
        await record_event(sign_in, Kind.SIGNED_IN, Actor.OWNER, None)
        assert await world.run() == Sent(delivered=1, failed=0)


async def test_one_bad_email_holds_no_other_one_back(
    world: World, sql: Sql, capsys: pytest.CaptureFixture[str]
) -> None:
    # At this time our own code breaks: in Colombo it is already the year 10000, and Python has no such year
    await sql(
        """
        WITH entry AS (
            INSERT INTO audit_event (seq, format, at, kind, actor, result, details, prev_hash, hash)
            VALUES (1000, 1, :at, 'signed_in', 'owner', 'allowed', '{}', sha256(''), sha256(''))
        ), told AS (INSERT INTO alert VALUES (1000))
        INSERT INTO alert_delivery (audit_seq, channel_id) SELECT 1000, id FROM alert_channel
        """,
        at=datetime(9999, 12, 31, 23, tzinfo=UTC),
    )
    await world.happens(Kind.TEST_ALERT)
    await world.happens(Kind.AUTHENTICATOR_ADDED)
    await world.happens(Kind.PASSWORD_CHANGED)
    await world.happens(Kind.JOB_FAILED, job=JobName.LOOK_FOR_LEFT_JOBS)
    world.server.does_with = {"Test alert": Does.REFUSES_IT, "Your password was changed": Does.HANGS_UP}
    for delivered in (2, 0, 0):
        assert await world.run() == Sent(delivered=delivered, failed=3)
        world.clock.forward(5 * MINUTE)
    assert world.server.subjects == ["Enclave is set up", "A job did not work"]
    log = capsys.readouterr().out
    assert '"kind": "SMTPDataError", "status": 554' in log
    assert '"kind": "SMTPServerDisconnected"' in log
    # The bug has a code, like every other one
    assert '"kind": "OverflowError", "place": "enclave.alerts.letters:_time"' in log and '"ref": "E-' in log


async def test_a_dead_mail_server_is_asked_once_and_not_for_each_email(world: World, sql: Sql) -> None:
    for _ in range(20):
        await world.happens(Kind.SIGNED_IN)
    world.server.does = Does.IS_BUSY
    assert await world.run() == Sent(delivered=0, failed=20)
    assert await world.run() == NOTHING
    assert world.server.connections == 1
    assert await sql("SELECT DISTINCT attempts FROM alert_delivery") == [(1,)]
    world.server.does = Does.TAKES_IT
    world.clock.forward(MINUTE)
    assert await world.run() == Sent(delivered=20, failed=0)


async def test_after_each_failed_try_the_wait_gets_longer(world: World, sql: Sql) -> None:
    await world.happens(Kind.TEST_ALERT)
    world.server.does = Does.REFUSES_IT
    waits = []
    for _ in range(6):
        began = world.clock()
        assert await world.run() == Sent(delivered=0, failed=1)
        ((next_try_at,),) = await sql("SELECT next_try_at FROM alert_delivery")
        waits.append(round((next_try_at - began) / MINUTE))
        world.clock.forward(next_try_at - world.clock())
    assert waits == [1, 2, 5, 10, 15, 15]


async def test_each_alert_counts_only_its_own_tries(world: World, sql: Sql) -> None:
    world.server.does = Does.REFUSES_IT
    await world.tries(Mistake.WRONG_PASSWORD)
    await world.run()
    await world.tries(Mistake.WRONG_PASSWORD)
    world.clock.forward(MINUTE)
    # Both are in the same email now
    assert await world.run() == Sent(delivered=0, failed=1)
    assert await sql("SELECT attempts FROM alert_delivery ORDER BY audit_seq") == [(2,), (1,)]


async def test_a_run_has_an_end(world: World, sql: Sql, monkeypatch: pytest.MonkeyPatch) -> None:
    """It must be over before the next try of its emails. Otherwise they would come twice."""
    monkeypatch.setattr(sending, "RUN_SECONDS", 1)
    await world.happens(Kind.TEST_ALERT)
    await world.happens(Kind.PASSWORD_CHANGED)
    await world.happens(Kind.AUTHENTICATOR_ADDED)
    world.server.does_with["Your password was changed"] = Does.HOLDS_IT
    assert await world.run() == Sent(delivered=1, failed=2)
    # What was sent in time is noted
    assert await sql("SELECT audit_seq FROM alert_delivery WHERE delivered_at IS NOT NULL") == [(1,)]


# The moment when it leaves


async def test_the_address_is_the_one_of_the_moment(world: World, sql: Sql) -> None:
    await world.happens(Kind.TEST_ALERT)
    await sql("UPDATE owner SET email = 'new@example.com'")
    await world.run()
    assert [email["To"] for email in world.server.received] == ["new@example.com"]


async def test_the_advice_fits_the_moment(world: World, sql: Sql) -> None:
    async def advice_about_a_try() -> str:
        world.clock.forward(15 * MINUTE)
        await world.run()
        return next(
            str(one.get_content()) for one in world.server.received if one["Subject"] == RIGHT_PASSWORD
        )

    await world.tries(Mistake.WRONG_CODE)
    await sql("UPDATE owner SET must_change_password = true")
    assert "So sign in now, and choose it yourself." in await advice_about_a_try()

    world.server.received.clear()
    await world.tries(Mistake.WRONG_CODE)
    await world.happens(Kind.PASSWORD_CHANGED)
    await sql("UPDATE owner SET must_change_password = false")
    assert "Your password was changed after that." in await advice_about_a_try()

    world.server.received.clear()
    await world.tries(Mistake.WRONG_CODE)
    assert "If that was you, you have to do nothing.\n" in await advice_about_a_try()


async def test_a_new_password_before_the_newest_try_does_not_count(world: World) -> None:
    await world.tries(Mistake.WRONG_CODE)
    await world.happens(Kind.PASSWORD_CHANGED)
    await world.tries(Mistake.WRONG_CODE)
    await world.run()
    about_both, _ = world.server.received
    assert "2 times" in about_both.get_content()
    assert "changed after that" not in about_both.get_content()


async def test_it_says_until_when_codes_from_the_app_are_refused(world: World, sql: Sql) -> None:
    first = world.clock() - timedelta(hours=1)
    await sql(
        "UPDATE owner SET wrong_code_times = array_fill(CAST(:first AS timestamptz), ARRAY[10])", first=first
    )
    await world.happens(Kind.APP_CODES_CLOSED, method=AuthMethod.APP_CODE, reason=Mistake.WRONG_CODE)
    await world.run()
    end = (first + timedelta(days=1)).astimezone(ZoneInfo("Asia/Colombo"))
    in_time = world.server.received.pop()
    assert in_time["Subject"] == CODES_REFUSED
    assert f"{end:%A}, {end.day} {end:%B %Y, %H:%M:%S} (Asia/Colombo)" in in_time.get_content()

    # The mail server was off for a day
    await world.happens(Kind.APP_CODES_CLOSED, method=AuthMethod.APP_CODE, reason=Mistake.WRONG_CODE)
    world.clock.forward(timedelta(hours=23))
    await world.run()
    late = world.server.received.pop()
    assert late["Subject"] == "Codes from your app were refused"
    assert "Now they work again." in late.get_content()


async def test_it_says_from_where(world: World) -> None:
    await world.happens(Kind.SIGNED_IN, ip="203.0.113.7")
    await world.happens(Kind.JOB_FAILED, job=JobName.LOOK_FOR_LEFT_JOBS)
    await world.run()
    from_outside, from_nowhere = world.server.received
    assert "From: 203[.]0[.]113[.]7" in from_outside.get_content()
    assert "From:" not in from_nowhere.get_content()


@pytest.mark.parametrize(
    ("failures", "words"), [(0, "It works again. You have to do nothing."), (2, "it still did not work")]
)
async def test_a_failed_job_says_if_it_works_again(failures: int, words: str, world: World, sql: Sql) -> None:
    await world.happens(Kind.JOB_FAILED, job=JobName.LOOK_FOR_LEFT_JOBS)
    await sql(
        "INSERT INTO timed_job (name, failures) VALUES ('look_for_left_jobs', :this), ('another', :that)",
        this=failures,
        that=2 - failures,
    )
    await world.run()
    (email,) = world.server.received
    assert words in email.get_content()


# What nobody may learn


@pytest.mark.usefixtures("impatient")
@pytest.mark.parametrize("env", ["dev", "prod"])
async def test_the_address_gets_into_no_log_and_no_other_table(
    env: str, world: World, sql: Sql, capsys: pytest.CaptureFixture[str]
) -> None:
    configure_logging(SETTINGS.model_copy(update={"enclave_env": env}))
    await world.happens(Kind.TEST_ALERT)
    bad = [does for does in Does if does not in (Does.TAKES_IT, Does.TAKES_IT_WITHOUT_A_GOODBYE)]
    for does in bad:
        world.server.does = does
        assert await world.run() == Sent(delivered=0, failed=1)
        world.clock.forward(15 * MINUTE)
    log = "".join(capsys.readouterr())
    assert log.count("email_failed") == len(bad)
    assert EMAIL not in log
    tables = await sql("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
    with_address = [table for (table,) in tables if EMAIL in str(await sql(f'SELECT * FROM "{table}"'))]
    assert with_address == ["owner"]
