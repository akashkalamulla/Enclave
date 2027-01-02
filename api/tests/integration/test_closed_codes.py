"""Ten wrong codes with the right password in 24 hours, from all addresses together (D39).

Then codes from the app are refused, also the right ones. A recovery code still works.
"""

import pytest
from browser import Browser
from fakes.phone import Phone
from fastapi import FastAPI
from helpers import Sql
from signing_in import (
    DONE,
    NO,
    at_the_same_moment,
    counted,
    is_signed_out,
    reasons,
    recover,
    sign_in,
    wrong_codes_before,
)
from sqlalchemy.ext.asyncio import AsyncEngine

NEW = "another test password"
NO_RECOVERY_CODE = "0000-0000"
TEN = [1] * 10


async def test_ten_wrong_codes_close_the_app_until_there_is_a_new_password(
    app: FastAPI, phone: Phone, recovery_codes: list[str], sql: Sql
) -> None:
    for _ in range(10):
        assert await sign_in(Browser(app), phone.wrong_code()) == NO
    code = phone.code()
    assert await sign_in(Browser(app), code) == NO
    assert await reasons(sql) == {"wrong_code": 10, "app_codes_closed": 1}

    browser = Browser(app)
    assert await recover(browser, recovery_codes[0]) == (200, {"next": "new_password", "codes_left": 9})
    # It lets only this browser in
    assert await sign_in(Browser(app), code) == NO
    assert (await browser.put("/security/password", {"new_password": NEW})).status_code == 200
    # Nobody has looked at this code before, so it is still good
    assert await sign_in(Browser(app), code, password=NEW) == DONE


async def test_a_complete_sign_in_does_not_begin_this_count_again(app: FastAPI, phone: Phone) -> None:
    """Otherwise a thief gets ten new tries each time the owner signs in."""
    answers = []
    for _ in range(5):
        for _ in range(2):
            assert await sign_in(Browser(app), phone.wrong_code()) == NO
        answers.append(await sign_in(Browser(app), phone.next_code()))
    assert answers == [*[DONE] * 4, NO]


async def test_when_the_first_one_is_a_day_old_it_opens_for_one_more_try(
    app: FastAPI, phone: Phone, sql: Sql
) -> None:
    await wrong_codes_before(sql, 23.9, *[1] * 9)
    assert await sign_in(Browser(app), phone.code()) == NO
    await wrong_codes_before(sql, 24.1, *[1] * 9)
    assert await sign_in(Browser(app), phone.code()) == DONE
    assert await sign_in(Browser(app), phone.wrong_code()) == NO
    assert await sign_in(Browser(app), phone.next_code()) == NO


async def test_while_it_is_closed_nothing_makes_that_longer(
    app: FastAPI, phone: Phone, recovery_codes: list[str], sql: Sql
) -> None:
    assert await sign_in(Browser(app), phone.code()) == DONE
    await wrong_codes_before(sql, *TEN)
    times = await sql("SELECT wrong_code_times FROM owner")
    for code in (phone.wrong_code(), phone.code(), phone.next_code()):
        assert await sign_in(Browser(app), code) == NO
    assert await recover(Browser(app), NO_RECOVERY_CODE) == NO
    assert await recover(Browser(app), recovery_codes[0]) == (200, {"next": "new_password", "codes_left": 9})
    assert await sql("SELECT wrong_code_times FROM owner") == times


async def test_every_wrong_code_counts_of_both_kinds(
    app: FastAPI, phone: Phone, recovery_codes: list[str], sql: Sql
) -> None:
    used = phone.code()
    assert await sign_in(Browser(app), used) == DONE
    assert (await recover(Browser(app), recovery_codes[0]))[0] == 200
    for number_ten in (
        sign_in(Browser(app), phone.wrong_code()),
        sign_in(Browser(app), used),
        recover(Browser(app), NO_RECOVERY_CODE),
        recover(Browser(app), recovery_codes[0]),
    ):
        await wrong_codes_before(sql, *[1] * 9)
        assert await number_ten == NO
        assert await sign_in(Browser(app), phone.next_code()) == NO
    assert await reasons(sql) == {None: 2, "wrong_code": 2, "used_code": 2, "app_codes_closed": 4}


async def test_without_the_right_password_nothing_counts(app: FastAPI, phone: Phone, sql: Sql) -> None:
    """Otherwise everybody could close the app for the owner."""
    await wrong_codes_before(sql, *[1] * 9)
    for wrong in ({"password": "a third test password"}, {"email": "ben@example.com"}):
        assert await sign_in(Browser(app), phone.wrong_code(), **wrong) == NO
        assert await recover(Browser(app), NO_RECOVERY_CODE, **wrong) == NO
    assert await sign_in(Browser(app), phone.code()) == DONE


@pytest.mark.usefixtures("no_turns")
async def test_only_one_of_five_at_once_is_number_ten(
    app: FastAPI, phone: Phone, sql: Sql, migrator: AsyncEngine
) -> None:
    await wrong_codes_before(sql, *[1] * 9)
    five = (sign_in(Browser(app), phone.wrong_code()) for _ in range(5))
    assert await at_the_same_moment(migrator, *five) == [NO] * 5
    assert await reasons(sql) == {"wrong_code": 1, "app_codes_closed": 4}


async def test_while_it_is_closed_three_codes_still_sign_everybody_out(
    app: FastAPI, phone: Phone, sql: Sql
) -> None:
    browser = Browser(app)
    assert await sign_in(browser, phone.code()) == DONE
    await wrong_codes_before(sql, *TEN)
    for _ in range(3):
        assert await sign_in(Browser(app), phone.wrong_code()) == NO
    assert await reasons(sql) == {None: 1, "app_codes_closed": 3}
    assert await counted(sql) == (3, True)
    assert await is_signed_out(browser)


async def test_times_that_a_wrong_clock_has_written_close_nothing(
    app: FastAPI, phone: Phone, sql: Sql
) -> None:
    a_year_ahead = -24 * 365
    await wrong_codes_before(sql, *[a_year_ahead] * 10)
    assert await sign_in(Browser(app), phone.code()) == DONE
