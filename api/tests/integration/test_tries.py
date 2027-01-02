"""A try is counted before its slow calculation (D39): the tries that an address has left, its lock,
and what happens when something breaks in the middle."""

import asyncio
from collections import Counter
from collections.abc import Iterator
from contextlib import suppress

import pytest
from audit_log import whole_log
from browser import Browser
from database import guard
from fakes.passwords import Held
from fakes.phone import Clock, Phone
from fastapi import FastAPI
from helpers import EMAIL, PASSWORD, Sql, free_places
from pydantic import SecretStr
from signing_in import (
    BUSY,
    DONE,
    NEW_PASSWORD,
    NO,
    Answer,
    is_in,
    is_locked,
    no,
    no_place_left,
    one_try_left,
    recover,
    sign_in,
    tries_left,
)
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from enclave.auth.passwords import Place
from enclave.auth.traces import write_joint_entry
from enclave.auth.tries import forget_tries

HERE = "203.0.113.7"
WRONG = "another password"
ANNA = {"email": EMAIL, "password": PASSWORD}
# In the line of the passwords, at the same time
PLACES = 22

QUARTER, HOUR, DAY = 900, 3600, 86400


@pytest.fixture
def held(app: FastAPI) -> Iterator[Held]:
    """No password is checked before the test says so."""
    app.state.passwords = held = Held()
    yield held
    held.close()


async def guess(app: FastAPI) -> Answer:
    """A wrong password from HERE. Everything has the right form, so it is calculated."""
    return await sign_in(Browser(app, HERE), "123456", password=WRONG)


async def start_setup(app: FastAPI) -> Answer:
    """From HERE too."""
    answer = await Browser(app, HERE).post("/setup", ANNA)
    return answer.status_code, answer.json()


async def goes_by(sql: Sql, seconds: int) -> None:
    """Nobody waits in a test. What the table says gets older."""
    await sql(
        "UPDATE ip_lockout SET last_try_at = last_try_at - make_interval(secs => :seconds),"
        " locked_until = locked_until - make_interval(secs => :seconds)",
        seconds=seconds,
    )


# The count


async def test_the_page_knows_the_numbers_before_the_first_try(app: FastAPI, sql: Sql) -> None:
    answer = await Browser(app).get("/auth/tries")
    assert (answer.status_code, answer.json()) == (200, {"tries_left": 5, "lock_seconds": QUARTER})
    # Everybody may ask. So asking leaves nothing behind
    assert await sql("SELECT * FROM ip_lockout") == []


async def test_five_wrong_tries_lock_this_address_and_no_other_one(
    app: FastAPI, phone: Phone, sql: Sql, calculations: list[str]
) -> None:
    for left in (4, 3, 2, 1):
        assert await guess(app) == no(left)
        assert await tries_left(app, HERE) == left
    # Number five hears it itself. "0 tries left" would tell nobody what happens now
    assert is_locked(await guess(app), QUARTER)
    assert await tries_left(app, HERE) == 0

    calculations.clear()
    answer = await Browser(app, HERE).post("/auth/password", ANNA | {"code": phone.code()})
    assert is_locked((answer.status_code, answer.json()), QUARTER)
    assert answer.headers["retry-after"] == str(answer.json()["lock_seconds"])
    assert calculations == []
    counts = "SELECT ip, result, reason, sum(tries) FROM login_attempt GROUP BY 1, 2, 3 ORDER BY result"
    assert await sql(counts) == [(HERE, "blocked", None, 1), (HERE, "refused", "wrong_password", 5)]
    # Nobody has looked at the code either, so it is not used up
    assert await sign_in(Browser(app), phone.code()) == DONE
    assert await tries_left(app, HERE) == 0


async def test_a_right_try_begins_the_count_again_also_as_number_five(app: FastAPI, phone: Phone) -> None:
    for left in (4, 3, 2, 1):
        assert await guess(app) == no(left)
    assert await sign_in(Browser(app, HERE), phone.code()) == DONE
    assert await tries_left(app, HERE) == 5
    assert await guess(app) == no(4)


async def test_the_brake_of_the_emails_works_from_one_device(app: FastAPI, phone: Phone) -> None:
    """Three wrong codes on purpose, and then a right one. An email tells the owner to do that (D38)."""
    for left in (4, 3, 2):
        assert await sign_in(Browser(app, HERE), phone.wrong_code()) == no(left)
    assert await sign_in(Browser(app, HERE), phone.code()) == NEW_PASSWORD


async def test_who_tries_while_it_is_locked_makes_the_lock_no_longer(app: FastAPI, sql: Sql) -> None:
    for _ in range(5):
        await guess(app)
    before = await sql("SELECT * FROM ip_lockout")
    for _ in range(5):
        assert is_locked(await guess(app))
    assert await sql("SELECT * FROM ip_lockout") == before


async def test_after_a_lock_there_are_five_again_and_the_next_lock_is_longer(app: FastAPI, sql: Sql) -> None:
    for lock, next_one in ((QUARTER, HOUR), (HOUR, DAY)):
        for _ in range(4):
            await guess(app)
        assert is_locked(await guess(app), lock)
        await goes_by(sql, lock)
        answer = await Browser(app, HERE).get("/auth/tries")
        assert answer.json() == {"tries_left": 5, "lock_seconds": next_one}
    assert await guess(app) == no(4, DAY)


async def test_fifty_at_once_are_counted_before_the_first_one_is_calculated(
    app: FastAPI, phone: Phone, held: Held
) -> None:
    fifty = [asyncio.create_task(guess(app)) for _ in range(50)]
    async with asyncio.timeout(10):
        while sum(one.done() for one in fifty) < 45:  # noqa: ASYNC110
            await asyncio.sleep(0.01)
    held.go.set()
    assert all(is_locked(answer) for answer in await asyncio.gather(*fifty))
    assert held.asked == 5


async def test_one_lock_is_one_entry_also_when_many_come_at_once(
    app: FastAPI, phone: Phone, sql: Sql
) -> None:
    await asyncio.gather(*(guess(app) for _ in range(12)))
    assert Counter(entry.kind for entry in await whole_log(sql)) == {
        "sign_in_refused": 4,
        "address_locked": 1,
        "address_blocked": 1,
    }


async def test_a_lock_that_is_gone_already_has_no_entry(
    app: FastAPI, phone: Phone, sql: Sql, monkeypatch: pytest.MonkeyPatch
) -> None:
    fits = Place.fits

    async def while_somebody_signs_in(place: Place, text: SecretStr, hashed: str) -> bool:
        """From the same address, with a try that was counted before this one."""
        async with app.state.sessions.begin() as session:
            await forget_tries(session, HERE)
        return await fits(place, text, hashed)

    monkeypatch.setattr(Place, "fits", while_somebody_signs_in)
    await one_try_left(sql, HERE)
    assert await guess(app) == no(5)
    (entry,) = await whole_log(sql)
    assert entry.kind == "sign_in_refused"
    assert entry.details == {"method": "password_totp", "reason": "wrong_password"}


async def test_twenty_mixed_tries_at_once_never_wait_for_each_other_for_ever(
    app: FastAPI, phone: Phone, recovery_codes: list[str], sql: Sql
) -> None:
    """Each one locks several rows. In another order, two could wait for each other, and one would break."""
    addresses = [f"198.51.100.{number}" for number in range(5)]
    await one_try_left(sql, addresses[0])
    # So some of them have a place in the log, and some share one entry
    await no_place_left(sql)
    await sql("DELETE FROM logged_ip WHERE ip IN ('192.0.2.1', '192.0.2.2')")
    tries = [
        one
        for number, ip in enumerate(addresses)
        for one in (
            sign_in(Browser(app, ip), phone.code()),
            sign_in(Browser(app, ip), phone.wrong_code()),
            sign_in(Browser(app, ip), phone.code(), password=WRONG),
            recover(Browser(app, ip), recovery_codes[number]),
        )
    ]
    async with asyncio.timeout(60), asyncio.TaskGroup() as worker:
        worker.create_task(write_joint_entry(app.state.sessions))
        answers = await asyncio.gather(*tries)
    assert {status for status, _ in answers} <= {200, 401, 423}
    assert await sql("SELECT sum(tries) FROM login_attempt") == [(20,)]


async def test_a_wrong_form_costs_no_try(app: FastAPI, phone: Phone, sql: Sql) -> None:
    browser = Browser(app, HERE)
    assert (await sign_in(browser, "12345"))[0] == 422
    # Another website can send only this, or a form. Otherwise every page that you visit could lock you out
    for path in ("/auth/password", "/auth/recovery-code", "/setup"):
        plain = await browser.send("POST", path, ANNA, {"Content-Type": "text/plain"})
        assert plain.status_code == 422
    assert await sql("SELECT * FROM ip_lockout") == []


async def test_a_full_line_costs_no_try(
    app: FastAPI, phone: Phone, recovery_codes: list[str], sql: Sql
) -> None:
    others = [app.state.passwords.take_place() for _ in range(PLACES)]
    for path, code in (
        ("/auth/password", {"code": phone.code()}),
        ("/auth/recovery-code", {"recovery_code": recovery_codes[0]}),
    ):
        answer = await Browser(app, HERE).post(path, ANNA | code)
        assert (answer.status_code, answer.json()) == BUSY
    assert await sql("SELECT * FROM ip_lockout") == [] and await sql("SELECT * FROM login_attempt") == []
    others[0].leave()
    assert await sign_in(Browser(app, HERE), phone.code()) == DONE


async def test_a_lock_that_a_wrong_clock_has_written_is_over(app: FastAPI, sql: Sql) -> None:
    for _ in range(5):
        await guess(app)
    await goes_by(sql, -365 * DAY)
    assert await guess(app) == NO


# Who is in stays in


async def test_who_is_signed_in_goes_on_while_the_address_is_locked(app: FastAPI, phone: Phone) -> None:
    browser = Browser(app, HERE)
    assert await sign_in(browser, phone.code()) == DONE
    for _ in range(5):
        await guess(app)
    assert await tries_left(app, HERE) == 0
    assert await is_in(browser)
    assert (await browser.post("/auth/logout")).status_code == 204


async def test_a_flood_from_one_address_leaves_everybody_else_alone(
    app: FastAPI, phone: Phone, migrator: AsyncEngine
) -> None:
    signed_in = Browser(app)
    assert await sign_in(signed_in, phone.code()) == DONE
    assert await guess(app) == NO
    async with migrator.begin() as somebody:
        await somebody.execute(text("SELECT 1 FROM ip_lockout WHERE ip = :ip FOR UPDATE"), {"ip": HERE})
        flood = [asyncio.create_task(guess(app)) for _ in range(51)]
        sent_away, _ = await asyncio.wait(flood, timeout=5, return_when=asyncio.FIRST_COMPLETED)
        assert [one.result() for one in sent_away] == [BUSY]
        # If the other 50 had all connections, this would wait for 5 seconds and then break
        async with asyncio.timeout(2):
            assert await is_in(signed_in)
        another_address = asyncio.create_task(sign_in(Browser(app), phone.next_code()))
        await asyncio.wait([another_address], timeout=0.2)
        assert not another_address.done()
    assert await another_address == DONE
    answers = await asyncio.gather(*flood)
    assert answers.count(BUSY) == 1 and await tries_left(app, HERE) == 0


@pytest.mark.parametrize(
    ("path", "more", "finished", "calculated"),
    [
        ("/auth/password", {"code": "123456"}, True, 1),
        ("/auth/recovery-code", {"recovery_code": "0000-0000"}, True, 2),
        ("/setup", {}, False, 1),
        ("/auth/password", {"code": "123456"}, False, 0),
    ],
    ids=["app code", "recovery code", "start of the setup", "sign-in before the setup is finished"],
)
async def test_a_flood_from_many_addresses_leaves_everybody_else_alone(
    path: str,
    more: dict[str, str],
    finished: bool,
    calculated: int,
    app: FastAPI,
    phone: Phone,
    sql: Sql,
    migrator: AsyncEngine,
    calculations: list[str],
) -> None:
    """Each of them writes into the log at the end, and there is only one next line in it. Who waits for
    that keeps no connection to the database."""
    if not finished:
        await sql("UPDATE owner SET setup_finished_at = NULL")
    async with migrator.begin() as somebody:
        await somebody.execute(text("SELECT 1 FROM audit_head FOR UPDATE"))
        body = {"email": EMAIL, "password": WRONG} | more
        flood = [asyncio.create_task(Browser(app).post(path, body)) for _ in range(12)]
        async with asyncio.timeout(10):
            while await sql("SELECT sum(tries) FROM ip_lockout") != [(12,)]:  # noqa: ASYNC110
                await asyncio.sleep(0.01)
            while len(calculations) < 12 * calculated:  # noqa: ASYNC110
                await asyncio.sleep(0.01)
        # Time enough to take all ten connections
        await asyncio.sleep(0.3)
        async with asyncio.timeout(2):
            assert await tries_left(app, HERE) == 5
        # They keep their places in the line of the passwords. So never more than 22 wait here
        assert free_places(app.state.passwords) == PLACES - 12
    assert {answer.status_code for answer in await asyncio.gather(*flood)} == {
        201 if path == "/setup" else 401
    }


# When it breaks in the middle


async def test_an_error_in_the_calculation_does_not_give_the_try_back(
    app: FastAPI, phone: Phone, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(*_: object) -> bool:
        raise MemoryError

    monkeypatch.setattr(Place, "fits", broken)
    status, body = await sign_in(Browser(app, HERE), phone.code())
    assert (status, body["code"]) == (500, "internal_error")
    assert await tries_left(app, HERE) == 4
    assert free_places(app.state.passwords) == PLACES


async def test_a_database_that_breaks_at_the_end_does_not_give_the_try_back(
    app: FastAPI, phone: Phone, sql: Sql, migrator: AsyncEngine
) -> None:
    async with migrator.begin() as connection:
        await guard(connection, on=False)
    await sql("DELETE FROM audit_head")
    for left, password in ((4, WRONG), (3, PASSWORD)):
        status, body = await sign_in(Browser(app, HERE), phone.code(), password=password)
        assert (status, body["code"]) == (500, "internal_error")
        assert await tries_left(app, HERE) == left
    assert free_places(app.state.passwords) == PLACES


async def test_a_browser_that_goes_away_does_not_get_the_try_back(
    app: FastAPI, phone: Phone, held: Held
) -> None:
    request = asyncio.create_task(guess(app))
    await held.until_asked(1)
    request.cancel()
    with suppress(asyncio.CancelledError):
        await request
    assert await tries_left(app, HERE) == 4
    assert free_places(held) == PLACES


# The setup is open for everybody until it is finished, and it calculates too


@pytest.mark.usefixtures("tables")
async def test_after_five_starts_of_the_setup_the_address_waits(
    app: FastAPI, clock: Clock, calculations: list[str]
) -> None:
    browser = Browser(app, HERE)
    for left in (4, 3, 2, 1, 0):
        assert (await browser.post("/setup", ANNA)).status_code == 201
        assert await tries_left(app, HERE) == left
    calculations.clear()
    assert is_locked(await start_setup(app))
    assert calculations == []
    assert (await Browser(app).post("/setup", ANNA | {"email": "ben@example.com"})).status_code == 201


@pytest.mark.usefixtures("tables")
async def test_the_finished_setup_begins_the_count_again(app: FastAPI, clock: Clock) -> None:
    browser = Browser(app, HERE)
    for _ in range(5):
        assert (await browser.post("/setup", ANNA)).status_code == 201
    # The address is locked, but the last one that started is inside
    phone = Phone((await browser.post("/security/totp")).json()["key"], clock)
    assert (await browser.post("/security/totp/confirm", {"code": phone.code()})).status_code == 200
    assert await tries_left(app, HERE) == 5


async def test_a_start_of_the_setup_costs_no_try_when_the_line_is_full(app: FastAPI, sql: Sql) -> None:
    others = [app.state.passwords.take_place() for _ in range(PLACES)]
    assert await start_setup(app) == BUSY
    assert await sql("SELECT * FROM ip_lockout") == [] and await sql("SELECT * FROM owner") == []
    for one in others:
        one.leave()


async def test_a_closed_setup_costs_no_try(app: FastAPI, phone: Phone, sql: Sql) -> None:
    for _ in range(6):
        assert await start_setup(app) == (409, {"code": "setup_closed"})
    assert await sql("SELECT * FROM ip_lockout") == []
