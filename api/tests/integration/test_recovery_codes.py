import pytest
from browser import Browser
from fakes.phone import Clock, Phone
from fastapi import FastAPI
from helpers import EMAIL, PASSWORD, Sql
from pydantic import SecretStr
from signing_in import (
    DONE,
    NO,
    Answer,
    at_the_same_moment,
    counted,
    is_in,
    is_locked,
    is_signed_out,
    no_place_left,
    one_try_left,
    reasons,
    recover,
    sign_in,
    wrong_codes_before,
)
from sqlalchemy.ext.asyncio import AsyncEngine

from enclave.server_key import ServerKey


def in_with(left: int, next_step: str = "done") -> Answer:
    return 200, {"next": next_step, "codes_left": left}


async def test_the_codes_of_the_setup_sign_in(app: FastAPI, clock: Clock, tables: None) -> None:
    first, second = Browser(app), Browser(app)
    await first.post("/setup", {"email": EMAIL, "password": PASSWORD})
    phone = Phone((await first.post("/security/totp")).json()["key"], clock)
    codes = (await first.post("/security/totp/confirm", {"code": phone.code()})).json()["recovery_codes"]
    assert await recover(second, codes[3]) == in_with(9)
    (session,) = [one for one in (await second.get("/sessions")).json()["sessions"] if one["this_one"]]
    assert session["method"] == "recovery_code"
    # The code of the setup is used up too
    assert await sign_in(Browser(app), phone.code()) == NO


async def test_each_code_works_once_and_then_it_counts_like_a_wrong_one(
    app: FastAPI, recovery_codes: list[str], sql: Sql
) -> None:
    browser = Browser(app)
    assert await recover(browser, recovery_codes[0]) == in_with(9)
    assert await counted(sql) == (0, False)
    assert await recover(Browser(app), recovery_codes[0]) == NO
    assert await counted(sql) == (1, False)
    assert await recover(Browser(app), recovery_codes[1]) == in_with(8)
    assert await counted(sql) == (0, False)
    assert await is_in(browser)
    assert await sql(
        "SELECT method, result, reason, sum(tries) FROM login_attempt GROUP BY 1, 2, 3 ORDER BY 2"
    ) == [
        ("recovery_code", "refused", "used_code", 1),
        ("recovery_code", "signed_in", None, 2),
    ]


async def test_it_may_be_typed_in_many_ways(app: FastAPI, recovery_codes: list[str]) -> None:
    def with_letters(code: str) -> str:
        return code.replace("0", "O").replace("1", "I")

    ways = [
        recovery_codes[0].lower(),
        recovery_codes[1].replace("-", ""),
        f" {recovery_codes[2].replace('-', ' ')} ",
        *(with_letters(code) for code in recovery_codes[3:6]),
        *(with_letters(code).lower().replace("i", "l") for code in recovery_codes[6:]),
    ]
    for left, typed in zip(range(9, -1, -1), ways, strict=True):
        assert await recover(Browser(app), typed) == in_with(left), typed


async def test_it_needs_the_right_email_and_password_and_is_not_used_up_without_them(
    app: FastAPI, recovery_codes: list[str], sql: Sql
) -> None:
    code = recovery_codes[0]
    assert await recover(Browser(app), code, password="another password") == NO
    assert await recover(Browser(app), code, email="ben@example.com") == NO
    assert await reasons(sql) == {"wrong_password": 1, "wrong_email": 1}
    assert await counted(sql) == (0, False)
    assert await recover(Browser(app), code) == in_with(9)


async def test_wrong_codes_of_both_kinds_are_counted_together(
    app: FastAPI, phone: Phone, recovery_codes: list[str], sql: Sql
) -> None:
    browser = Browser(app)
    assert await recover(browser, recovery_codes[0]) == in_with(9)
    assert await sign_in(Browser(app), phone.wrong_code()) == NO
    assert await recover(Browser(app), "0000-0000") == NO
    assert await is_in(browser)
    assert await recover(Browser(app), recovery_codes[0]) == NO
    assert await counted(sql) == (3, True)
    assert await is_signed_out(browser)
    assert await reasons(sql) == {None: 1, "wrong_code": 2, "used_code": 1}
    assert await recover(browser, recovery_codes[1]) == in_with(8, "new_password")


@pytest.mark.usefixtures("no_turns")
async def test_the_same_code_five_times_at_once_lets_only_one_in(
    app: FastAPI, recovery_codes: list[str], sql: Sql, migrator: AsyncEngine
) -> None:
    answers = await at_the_same_moment(
        migrator, *(recover(Browser(app), recovery_codes[0]) for _ in range(5))
    )
    assert answers.count(in_with(9)) == 1 and answers.count(NO) == 4
    assert await reasons(sql) == {None: 1, "used_code": 4}
    assert await sql("SELECT count(*) FROM recovery_code WHERE used_at IS NOT NULL") == [(1,)]


@pytest.mark.parametrize("place_in_the_log", [True, False])
@pytest.mark.parametrize("number_five", [False, True])
async def test_every_no_is_the_same_work(
    number_five: bool,
    place_in_the_log: bool,
    app: FastAPI,
    recovery_codes: list[str],
    sql: Sql,
    calculations: list[str],
    commands: list[str],
) -> None:
    if not place_in_the_log:
        await no_place_left(sql)
    work = []

    async def refused(code: str, **changed: str) -> None:
        browser = Browser(app)
        if number_five:
            await one_try_left(sql, browser.ip)
        calculations.clear()
        commands.clear()
        answer = await recover(browser, code, **changed)
        assert is_locked(answer) if number_five else answer == NO
        work.append((list(calculations), list(commands)))

    await recover(Browser(app), recovery_codes[0])
    await refused(recovery_codes[1], email="ben@example.com")
    await refused(recovery_codes[1], password="another password")
    await refused("0000-0000", password="another password")
    await refused("0000-0000")
    await refused(recovery_codes[0])  # A used one
    await refused("0000-0000")  # The third one in a row: here the tripwire fires
    await wrong_codes_before(sql, *[1] * 9)
    await refused("0000-0000")  # Number ten in a day: here the app closes
    await refused("0000-0000")
    assert len(work[0][0]) == 2
    assert all(one == work[0] for one in work)


async def test_it_still_works_when_the_server_key_is_lost(app: FastAPI, recovery_codes: list[str]) -> None:
    app.state.server_key = ServerKey(SecretStr("B" * 43 + "="))
    assert await recover(Browser(app), recovery_codes[0]) == in_with(9)


async def test_before_the_setup_is_finished_it_does_not_work(
    app: FastAPI, recovery_codes: list[str], sql: Sql
) -> None:
    await sql("UPDATE owner SET setup_finished_at = NULL")
    assert await recover(Browser(app), recovery_codes[0]) == NO
    assert await reasons(sql) == {"setup_not_finished": 1}


@pytest.mark.parametrize(
    "changed",
    [
        {"recovery_code": ""},
        {"recovery_code": "7Q4K-9ZX"},
        {"recovery_code": "7Q4K-9ZXCD"},
        {"recovery_code": "UUUU-UUUU"},
        {"recovery_code": "\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668"},
        {"recovery_code": "7Q4K9ZX\ud800"},
        {"recovery_code": "7Q4K9ZXC" + " " * 13},
        {"password": "p" * 201},
        {"password": "\ud800"},
        {"email": "e" * 255},
    ],
)
async def test_wrong_input_is_refused_before_anything_is_calculated(
    changed: dict[str, str], app: FastAPI, recovery_codes: list[str], sql: Sql, calculations: list[str]
) -> None:
    fields = {"email": EMAIL, "password": PASSWORD, "recovery_code": recovery_codes[0]} | changed
    answer = await Browser(app).post("/auth/recovery-code", fields)
    assert (answer.status_code, answer.json()["code"]) == (422, "validation_failed")
    assert answer.json()["fields"][0]["loc"] == ["body", *changed]
    assert calculations == [] and await reasons(sql) == {}


async def test_no_code_gets_into_the_log(
    app: FastAPI, recovery_codes: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    await recover(Browser(app), recovery_codes[0])
    await recover(Browser(app), recovery_codes[0])
    await recover(Browser(app), recovery_codes[0] + "X")
    log = "".join(capsys.readouterr())
    assert log.count('"request"') >= 3
    assert recovery_codes[0] not in log and recovery_codes[0].replace("-", "") not in log


async def test_the_app_still_works_beside_them(app: FastAPI, phone: Phone, recovery_codes: list[str]) -> None:
    assert await recover(Browser(app), recovery_codes[0]) == in_with(9)
    assert await sign_in(Browser(app), phone.code()) == DONE
