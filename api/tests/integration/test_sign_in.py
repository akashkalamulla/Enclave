import asyncio

import httpx2
import pytest
from browser import Browser
from fakes.passwords import Held
from fakes.phone import Clock, Phone
from fastapi import FastAPI
from helpers import EMAIL, NO_APP_CODES, PASSWORD, SETTINGS, Sql, get
from pydantic import SecretStr
from signing_in import (
    BUSY,
    DONE,
    NEW_PASSWORD,
    NO,
    at_the_same_moment,
    counted,
    is_in,
    is_locked,
    is_signed_out,
    no,
    no_place_left,
    one_try_left,
    reasons,
    sign_in,
    wrong_codes_before,
)
from sqlalchemy.ext.asyncio import AsyncEngine

from enclave import db
from enclave.auth.passwords import Place
from enclave.main import create_app
from enclave.server_key import ServerKey


async def test_email_password_and_code_sign_in(app: FastAPI, phone: Phone, sql: Sql) -> None:
    browser = Browser(app)
    assert await sign_in(browser, phone.code()) == DONE
    (session,) = (await browser.get("/sessions")).json()["sessions"]
    assert session["method"] == "password_totp"
    assert await sql("SELECT ip, method, result, reason, tries FROM login_attempt") == [
        (browser.ip, "password_totp", "signed_in", None, 1)
    ]


async def test_the_email_may_be_typed_with_big_letters_and_spaces(app: FastAPI, phone: Phone) -> None:
    assert await sign_in(Browser(app), phone.code(), email=" Anna@Example.COM ") == DONE


async def test_an_owner_whose_address_the_setup_would_refuse_today_is_not_locked_out(
    app: FastAPI, phone: Phone, sql: Sql
) -> None:
    await sql("UPDATE owner SET email = 'anna@example,com'")
    assert await sign_in(Browser(app), phone.code(), email="anna@example,com") == DONE


def every_word(answer: httpx2.Response) -> tuple[str, str]:
    """All of it. Only the seconds of a lock may be less than 900: as many as this answer has taken."""
    left = answer.json()["lock_seconds"]
    assert 900 - answer.elapsed.total_seconds() <= left <= 900
    return answer.text.replace(str(left), "900"), str(answer.headers).replace(str(left), "900")


@pytest.mark.parametrize("number_five", [False, True])
async def test_every_no_is_the_same_and_leaves_its_own_trace(
    number_five: bool, app: FastAPI, phone: Phone, sql: Sql
) -> None:
    async def body(**changed: str) -> httpx2.Response:
        browser = Browser(app)
        if number_five:
            await one_try_left(sql, browser.ip)
        fields = {"email": EMAIL, "password": PASSWORD, "code": phone.code()} | changed
        return await browser.post("/auth/password", fields)

    await sign_in(Browser(app), phone.code())
    answers = [
        await body(),  # This code was used a moment ago
        await body(email="ben@example.com"),
        await body(password="another password"),
        await body(password=""),
        await body(code=phone.wrong_code()),
        await body(email="ben@example.com", password="another password", code=phone.wrong_code()),
        await body(code=phone.wrong_code()),  # The third one in a row: the tripwire fires
    ]
    assert await counted(sql) == (3, True)
    await wrong_codes_before(sql, *[1] * 9)
    answers += [
        await body(code=phone.wrong_code()),  # Number ten in a day: now the app is closed
        await body(code=phone.code(later=30)),  # A right one
    ]
    for answer in answers:
        came = (answer.status_code, answer.json())
        assert is_locked(came) if number_five else came == NO
    assert {every_word(answer) for answer in answers} == {every_word(answers[0])}
    assert await reasons(sql) == {
        None: 1,
        "used_code": 1,
        "wrong_email": 2,
        "wrong_password": 2,
        "wrong_code": 3,
        "app_codes_closed": 1,
    }


@pytest.mark.parametrize("unfinished", [False, True])
async def test_before_the_setup_is_finished_nobody_signs_in(
    unfinished: bool, app: FastAPI, phone: Phone, sql: Sql
) -> None:
    await sql("UPDATE owner SET setup_finished_at = NULL" if unfinished else "DELETE FROM owner")
    assert await sign_in(Browser(app), phone.code()) == NO
    assert await reasons(sql) == {"setup_not_finished": 1}


@pytest.mark.parametrize("missing", ["email", "password", "code"])
async def test_one_part_alone_is_never_enough_and_nothing_is_checked(
    missing: str, app: FastAPI, phone: Phone, sql: Sql, calculations: list[str]
) -> None:
    fields = {"email": EMAIL, "password": PASSWORD, "code": phone.code()}
    del fields[missing]
    answer = await Browser(app).post("/auth/password", fields)
    assert (answer.status_code, answer.json()) == (
        422,
        {"code": "validation_failed", "fields": [{"loc": ["body", missing], "type": "missing"}]},
    )
    assert calculations == [] and await reasons(sql) == {}


@pytest.mark.parametrize(
    ("field", "typed"),
    [
        *(("code", code) for code in NO_APP_CODES),
        ("password", "p" * 201),
        ("password", "\ud800"),
        ("email", "e" * 255),
        ("email", "\ud800"),
    ],
)
async def test_wrong_input_is_refused_before_anything_is_calculated(
    field: str, typed: str, app: FastAPI, phone: Phone, sql: Sql, calculations: list[str]
) -> None:
    fields = {"email": EMAIL, "password": PASSWORD, "code": phone.code()} | {field: typed}
    answer = await Browser(app).post("/auth/password", fields)
    assert (answer.status_code, answer.json()["code"]) == (422, "validation_failed")
    assert calculations == [] and await reasons(sql) == {}


async def test_a_code_works_only_once_and_then_the_next_one(app: FastAPI, phone: Phone, clock: Clock) -> None:
    first, second = Browser(app), Browser(app)
    code = phone.code()
    assert await sign_in(first, code) == DONE
    assert await sign_in(second, code) == NO
    clock.forward(30)
    assert await sign_in(second, code) == no(3)
    assert await sign_in(second, phone.code()) == DONE
    assert await is_in(first)


async def test_with_a_wrong_password_the_code_is_not_used_up(app: FastAPI, phone: Phone) -> None:
    code = phone.code()
    assert await sign_in(Browser(app), code, password="another password") == NO
    assert await sign_in(Browser(app), code) == DONE


# The tripwire


async def test_the_third_wrong_code_in_a_row_ends_everything(
    app: FastAPI, phone: Phone, clock: Clock, sql: Sql
) -> None:
    desktop, tablet = Browser(app), Browser(app)
    assert await sign_in(desktop, phone.code()) == DONE
    assert await sign_in(tablet, phone.next_code()) == DONE
    for count in (1, 2):
        assert await sign_in(Browser(app), phone.wrong_code()) == NO
        assert await counted(sql) == (count, False)
    # Time does not help
    clock.forward(3600)
    assert await is_in(desktop) and await is_in(tablet)
    assert await sign_in(Browser(app), phone.wrong_code()) == NO
    assert await counted(sql) == (3, True)
    assert await is_signed_out(desktop) and await is_signed_out(tablet)


async def test_a_complete_sign_in_begins_the_count_again(app: FastAPI, phone: Phone, sql: Sql) -> None:
    for _ in range(3):
        for _ in range(2):
            assert await sign_in(Browser(app), phone.wrong_code()) == NO
        assert await sign_in(Browser(app), phone.next_code()) == DONE
        assert await counted(sql) == (0, False)


async def test_a_wrong_password_or_email_between_them_changes_nothing(
    app: FastAPI, phone: Phone, sql: Sql
) -> None:
    for count in (1, 2, 3):
        assert await counted(sql) == (count - 1, False)
        for wrong in ({"password": "another password"}, {"email": "ben@example.com"}):
            assert await sign_in(Browser(app), phone.code(), **wrong) == NO
            assert await sign_in(Browser(app), phone.wrong_code(), **wrong) == NO
        assert await sign_in(Browser(app), phone.wrong_code()) == NO
    assert await counted(sql) == (3, True)


async def test_a_used_code_counts_too(app: FastAPI, phone: Phone, sql: Sql) -> None:
    browser, code = Browser(app), phone.code()
    assert await sign_in(browser, code) == DONE
    for _ in range(3):
        assert await sign_in(Browser(app), code) == NO
    assert await counted(sql) == (3, True)
    assert await is_signed_out(browser)


async def test_after_it_the_old_password_opens_only_the_new_one_and_a_thief_can_not_end_that(
    app: FastAPI, phone: Phone, sql: Sql
) -> None:
    for _ in range(3):
        await sign_in(Browser(app), phone.wrong_code())
    browser = Browser(app)
    assert await sign_in(browser, phone.next_code()) == NEW_PASSWORD
    # Not more: number ten would close the app, and then the right code of the owner is refused too
    for _ in range(6):
        assert await sign_in(Browser(app), phone.wrong_code()) == NO
    answer = await browser.get("/sessions")
    assert (answer.status_code, answer.json()) == (403, {"code": "new_password_needed"})
    # Signing in alone does not end the alarm
    assert await sign_in(Browser(app), phone.next_code()) == NEW_PASSWORD
    assert await counted(sql) == (9, True)


# At the same moment


async def test_a_double_click_signs_in_once_and_the_session_stays(
    app: FastAPI, phone: Phone, sql: Sql
) -> None:
    browsers, code = [Browser(app), Browser(app)], phone.code()
    answers = await asyncio.gather(*(sign_in(browser, code) for browser in browsers))
    assert sorted(answers, key=str) == [DONE, NO]
    assert [await is_in(browser) for browser in browsers] == [answer == DONE for answer in answers]
    assert await counted(sql) == (1, False)


@pytest.mark.usefixtures("no_turns")
async def test_the_same_code_five_times_at_once_lets_only_one_in(
    app: FastAPI, phone: Phone, sql: Sql, migrator: AsyncEngine
) -> None:
    code = phone.code()
    answers = await at_the_same_moment(migrator, *(sign_in(Browser(app), code) for _ in range(5)))
    assert answers.count(DONE) == 1 and answers.count(NO) == 4
    assert await reasons(sql) == {None: 1, "used_code": 4}
    assert len(await sql("SELECT * FROM session")) == 1


@pytest.mark.usefixtures("no_turns")
async def test_three_wrong_codes_at_once_are_three(
    app: FastAPI, phone: Phone, sql: Sql, migrator: AsyncEngine
) -> None:
    browser = Browser(app)
    await sign_in(browser, phone.code())
    await at_the_same_moment(migrator, *(sign_in(Browser(app), phone.wrong_code()) for _ in range(3)))
    assert await counted(sql) == (3, True)
    assert await is_signed_out(browser)


async def test_the_old_password_is_worth_nothing_as_soon_as_a_new_one_is_saved(
    app: FastAPI, phone: Phone, sql: Sql, monkeypatch: pytest.MonkeyPatch
) -> None:
    fits = Place.fits

    async def fits_and_then_it_is_changed(place: Place, text: SecretStr, hashed: str) -> bool:
        good = await fits(place, text, hashed)
        await sql("UPDATE owner SET password_hash = '$argon2id$another'")
        return good

    monkeypatch.setattr(Place, "fits", fits_and_then_it_is_changed)
    assert await sign_in(Browser(app), phone.code()) == NO
    assert await reasons(sql) == {"wrong_password": 1}
    assert await sql("SELECT * FROM session") == []


# What nobody may notice


@pytest.mark.parametrize("place_in_the_log", [True, False])
@pytest.mark.parametrize("number_five", [False, True])
@pytest.mark.parametrize("switch_on", [True, False])
async def test_every_no_is_the_same_work(
    switch_on: bool,
    number_five: bool,
    place_in_the_log: bool,
    app: FastAPI,
    phone: Phone,
    sql: Sql,
    calculations: list[str],
    commands: list[str],
) -> None:
    # The tripwire is always an alert, a wrong sign-in only with its switch
    await sql("UPDATE alert_rule SET enabled = :on", on=switch_on)
    if not place_in_the_log:
        # Then a wrong password makes the joint entry, or none. And the right one has its own
        await no_place_left(sql)
    work = []

    async def refused(code: str, **changed: str) -> None:
        browser = Browser(app)
        if number_five:
            await one_try_left(sql, browser.ip)
        calculations.clear()
        commands.clear()
        answer = await sign_in(browser, code, **changed)
        assert is_locked(answer) if number_five else answer == NO
        work.append((list(calculations), list(commands)))

    await sign_in(Browser(app), phone.code())
    await refused(phone.wrong_code(), email="ben@example.com")
    await refused(phone.wrong_code(), password="another password")
    await refused(phone.wrong_code())
    await refused(phone.code())  # A used one
    await refused(phone.wrong_code())  # The third one in a row: here the tripwire fires
    await refused(phone.wrong_code())
    await wrong_codes_before(sql, *[1] * 9)
    await refused(phone.wrong_code())  # Number ten in a day: here the app closes
    await refused(phone.next_code())  # A right one
    await refused(phone.wrong_code())
    assert len(work[0][0]) == 1 and len(work[0][1]) >= 8
    for table in ("audit_event", "alert", "alert_delivery"):
        assert sum(f"INSERT INTO {table} " in command for command in work[0][1]) == 1
    assert all(one == work[0] for one in work)


async def test_many_at_once_leave_the_rest_of_the_server_alone(
    phone: Phone, clock: Clock, app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Only one connection: if a sign-in kept it while it calculates, nobody else would get through
    monkeypatch.setattr(db, "CONNECTIONS", 1)
    small = create_app(SETTINGS.model_copy(update={"db_app_url": app.state.settings.db_app_url}))
    small.state.clock = clock
    small.state.passwords = held = Held()
    async with small.router.lifespan_context(small):
        many = [asyncio.create_task(sign_in(Browser(small), phone.wrong_code())) for _ in range(30)]
        # These have a place. Number 23 is too many, and hears it at once
        await held.until_asked(22)
        sent_away, _ = await asyncio.wait(many, timeout=1)
        assert [one.result() for one in sent_away] == [BUSY] * 8
        assert (await get(small, "/api/v1/healthz")).status_code == 200
        held.go.set()
        answers = await asyncio.gather(*many)
    held.close()
    assert answers.count(BUSY) == 8 and answers.count(NO) == 22


async def test_with_another_server_key_it_is_an_error_and_never_a_wrong_code(
    app: FastAPI, phone: Phone, sql: Sql
) -> None:
    app.state.server_key = ServerKey(SecretStr("B" * 43 + "="))
    for password in (PASSWORD, "another password"):
        status, body = await sign_in(Browser(app), phone.code(), password=password)
        assert (status, body["code"]) == (500, "internal_error")
    assert await counted(sql) == (0, False)


async def test_nothing_secret_gets_into_the_log(
    app: FastAPI, phone: Phone, capsys: pytest.CaptureFixture[str]
) -> None:
    browser, code = Browser(app), phone.code()
    await sign_in(browser, code)
    await sign_in(Browser(app), code)
    await Browser(app).post("/auth/password", {"email": EMAIL, "password": PASSWORD, "code": "typed"})
    log = "".join(capsys.readouterr())
    assert log.count('"request"') >= 3
    for secret in (EMAIL, "example.com", PASSWORD, f'"{code}"', "typed", *browser.cookies.values()):
        assert secret not in log
