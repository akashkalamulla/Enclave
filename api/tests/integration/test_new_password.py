import asyncio

import pytest
from browser import Browser
from fakes.passwords import Interrupted
from fakes.phone import Phone
from fastapi import FastAPI
from helpers import PASSWORD, Sql
from signing_in import DONE, NEW_PASSWORD, NO, Answer, counted, is_in, is_signed_out, recover, sign_in

NEW = "another test password"
SIGNED_OUT: Answer = (401, {"code": "signed_out"})


async def choose(browser: Browser, password: str) -> Answer:
    answer = await browser.put("/security/password", {"new_password": password})
    return answer.status_code, answer.json()


@pytest.fixture
async def choosing(app: FastAPI, phone: Phone) -> Browser:
    """The tripwire has fired, and the owner came in with the old password and a right code."""
    for _ in range(3):
        assert await sign_in(Browser(app), phone.wrong_code()) == NO
    browser = Browser(app)
    assert await sign_in(browser, phone.code()) == NEW_PASSWORD
    return browser


async def test_a_new_password_ends_the_alarm(app: FastAPI, phone: Phone, choosing: Browser, sql: Sql) -> None:
    before = choosing.copy()
    thief = Browser(app)
    assert await sign_in(thief, phone.next_code()) == NEW_PASSWORD

    assert await choose(choosing, NEW) == DONE
    assert await is_in(choosing)
    assert await counted(sql) == (0, False)
    assert choosing.cookies != before.cookies
    assert await choose(before, NEW) == SIGNED_OUT
    assert await choose(thief, "the password of a thief") == SIGNED_OUT

    assert await sign_in(Browser(app), phone.next_code()) == NO
    assert await counted(sql) == (0, False)
    assert await sign_in(Browser(app), phone.code(), password=NEW) == DONE
    ((stored,),) = await sql("SELECT password_hash FROM owner")
    assert stored.startswith("$argon2id$v=19$m=65536,t=3,p=4$")


async def test_a_recovery_code_opens_the_same_way(
    app: FastAPI, phone: Phone, recovery_codes: list[str]
) -> None:
    for _ in range(3):
        await sign_in(Browser(app), phone.wrong_code())
    browser = Browser(app)
    assert await recover(browser, recovery_codes[0]) == (200, {"next": "new_password", "codes_left": 9})
    assert await choose(browser, NEW) == DONE
    (session,) = (await browser.get("/sessions")).json()["sessions"]
    assert session["method"] == "recovery_code"


async def test_the_same_password_again_is_refused_and_the_next_try_works(choosing: Browser, sql: Sql) -> None:
    before = await sql("SELECT * FROM owner")
    assert await choose(choosing, PASSWORD) == (400, {"code": "same_password"})
    assert await sql("SELECT * FROM owner") == before
    assert await choose(choosing, NEW) == DONE


async def test_without_the_alarm_it_is_closed(app: FastAPI, phone: Phone) -> None:
    browser = Browser(app)
    assert await sign_in(browser, phone.code()) == DONE
    assert await choose(browser, NEW) == (403, {"code": "step_up_needed"})
    assert await sign_in(Browser(app), phone.next_code()) == DONE


async def test_two_new_passwords_at_once_and_only_one_counts(
    app: FastAPI, phone: Phone, choosing: Browser
) -> None:
    other = Browser(app)
    assert await sign_in(other, phone.next_code()) == NEW_PASSWORD
    answers = await asyncio.gather(choose(choosing, NEW), choose(other, "the other new password"))
    assert sorted(answers, key=str) == [DONE, SIGNED_OUT]
    right = NEW if answers[0] == DONE else "the other new password"
    assert await sign_in(Browser(app), phone.next_code(), password=right) == DONE


async def test_who_is_signed_out_in_the_middle_changes_nothing(
    app: FastAPI, choosing: Browser, sql: Sql
) -> None:
    before = await sql("SELECT * FROM owner")
    same = choosing.copy()
    app.state.passwords = Interrupted(lambda: same.post("/auth/logout"))
    assert await choose(choosing, NEW) == SIGNED_OUT
    assert await sql("SELECT * FROM owner") == before


@pytest.mark.parametrize("change", ["password_hash = '$argon2id$another'", "must_change_password = false"])
async def test_it_saves_nothing_when_the_owner_changes_in_the_middle(
    change: str, app: FastAPI, choosing: Browser, sql: Sql
) -> None:
    app.state.passwords = Interrupted(lambda: sql(f"UPDATE owner SET {change}"))
    assert await choose(choosing, NEW) == SIGNED_OUT
    # Saving a new password would also set this to 0
    assert await sql("SELECT wrong_codes FROM owner") == [(3,)]


async def test_after_it_three_wrong_codes_fire_again(
    app: FastAPI, phone: Phone, choosing: Browser, sql: Sql
) -> None:
    assert await choose(choosing, NEW) == DONE
    for _ in range(3):
        assert await is_in(choosing)
        assert await sign_in(Browser(app), phone.wrong_code(), password=NEW) == NO
    assert await counted(sql) == (3, True)
    assert await is_signed_out(choosing)


@pytest.mark.parametrize("password", ["", "eleven-sign", "p" * 201, "half a letter \ud800"])
async def test_wrong_input_is_refused_before_anything_is_calculated(
    password: str, choosing: Browser, sql: Sql, calculations: list[str]
) -> None:
    before = await sql("SELECT * FROM owner")
    status, body = await choose(choosing, password)
    assert (status, body["code"]) == (422, "validation_failed")
    assert calculations == [] and await sql("SELECT * FROM owner") == before


async def test_no_password_gets_into_the_log(choosing: Browser, capsys: pytest.CaptureFixture[str]) -> None:
    await choose(choosing, PASSWORD)
    await choose(choosing, NEW)
    log = "".join(capsys.readouterr())
    assert log.count('"request"') >= 2 and PASSWORD not in log and NEW not in log
