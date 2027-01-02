import asyncio
import json
import re
from urllib.parse import parse_qs, urlsplit

import pytest
from browser import Browser
from fakes.passwords import Interrupted
from fakes.phone import Clock, Phone
from fastapi import FastAPI
from helpers import EMAIL, NO_APP_CODES, PASSWORD, Sql
from pydantic import SecretStr
from signing_in import at_the_same_moment
from sqlalchemy.ext.asyncio import AsyncEngine

from enclave.server_key import ServerKey

pytestmark = pytest.mark.usefixtures("tables")

ANNA = {"email": EMAIL, "password": PASSWORD}
BEN = {"email": "ben@example.com", "password": "another test password"}
CLOSED = (409, {"code": "setup_closed"})
WRONG = (400, {"code": "wrong_code"})
SIGNED_OUT = (401, {"code": "signed_out"})


async def started(app: FastAPI, who: dict[str, str] = ANNA) -> Browser:
    browser = Browser(app)
    assert (await browser.post("/setup", who)).status_code == 201
    return browser


async def scanned(browser: Browser, clock: Clock) -> Phone:
    answer = await browser.post("/security/totp")
    assert answer.status_code == 200
    return Phone(answer.json()["key"], clock)


async def confirm(browser: Browser, code: str) -> tuple[int, dict[str, object]]:
    answer = await browser.post("/security/totp/confirm", {"code": code})
    return answer.status_code, answer.json()


async def is_open(app: FastAPI) -> bool:
    return bool((await Browser(app).get("/setup")).json()["open"])


async def test_the_whole_setup(app: FastAPI, clock: Clock, sql: Sql) -> None:
    assert await is_open(app)
    browser = await started(app)
    asked = (await browser.post("/security/totp")).json()
    address = urlsplit(asked["address"])
    assert (address.scheme, address.netloc, address.path) == (
        "otpauth",
        "totp",
        "/Enclave:anna%40example.com",
    )
    assert parse_qs(address.query) == {"secret": [asked["key"]], "issuer": ["Enclave"]}
    assert await is_open(app)

    status, body = await confirm(browser, Phone(asked["key"], clock).code())
    codes = body["recovery_codes"]
    assert status == 200 and isinstance(codes, list) and len(set(codes)) == 10
    assert all(re.fullmatch("[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}", code) for code in codes)
    assert not await is_open(app)
    (session,) = (await browser.get("/sessions")).json()["sessions"]
    assert session["this_one"] and session["method"] == "password_totp"
    ((step, wrong),) = await sql("SELECT totp_last_step, wrong_codes FROM owner")
    assert (step, wrong) == (int(clock()) // 30, 0)


async def test_before_the_first_code_only_the_setup_is_open(app: FastAPI) -> None:
    browser = await started(app)
    answer = await browser.get("/sessions")
    assert (answer.status_code, answer.json()) == (403, {"code": "setup_not_finished"})


async def test_the_session_gets_a_new_token_with_the_first_code(app: FastAPI, clock: Clock) -> None:
    browser = await started(app)
    phone = await scanned(browser, clock)
    before = browser.copy()
    assert (await confirm(browser, phone.code()))[0] == 200
    assert browser.cookies != before.cookies
    answer = await before.get("/sessions")
    assert (answer.status_code, answer.json()) == SIGNED_OUT


async def test_secrets_are_never_readable_in_the_database(app: FastAPI, clock: Clock, sql: Sql) -> None:
    browser = await started(app)
    key = (await browser.post("/security/totp")).json()["key"]
    codes = (await confirm(browser, Phone(key, clock).code()))[1]["recovery_codes"]
    assert isinstance(codes, list)
    ((owner, locked),) = await sql("SELECT owner::text, totp_secret_enc FROM owner")
    assert PASSWORD not in owner and key.encode() not in locked
    hashes = [row[0] for row in await sql("SELECT code_hash FROM recovery_code WHERE used_at IS NULL")]
    assert len(set(hashes)) == 10
    assert not any(code in one or code.replace("-", "") in one for code in codes for one in hashes)
    # One salt for the whole set, and the full strength
    assert {one.rsplit("$", 1)[0] for one in hashes} == {hashes[0].rsplit("$", 1)[0]}
    assert hashes[0].startswith("$argon2id$v=19$m=65536,t=3,p=4$")


async def test_a_wrong_code_does_not_count_and_the_next_try_works(
    app: FastAPI, clock: Clock, sql: Sql
) -> None:
    browser = await started(app)
    assert await confirm(browser, "123456") == WRONG  # There is no app yet
    phone = await scanned(browser, clock)
    for _ in range(4):
        assert await confirm(browser, phone.wrong_code()) == WRONG
    assert await sql("SELECT wrong_codes, must_change_password FROM owner") == [(0, False)]
    assert (await confirm(browser, phone.code()))[0] == 200


async def test_back_and_again_makes_a_new_key_and_the_old_one_is_worth_nothing(
    app: FastAPI, clock: Clock
) -> None:
    browser = await started(app)
    first, second = await scanned(browser, clock), await scanned(browser, clock)
    assert await confirm(browser, first.code()) == WRONG
    assert (await confirm(browser, second.code()))[0] == 200


async def test_starting_again_replaces_the_unfinished_owner(app: FastAPI, clock: Clock, sql: Sql) -> None:
    first = await started(app)
    old_phone = await scanned(first, clock)
    await sql("UPDATE owner SET wrong_codes = 1, wrong_code_times = ARRAY[now()]")
    second = await started(app, BEN)
    for path in ("/security/totp", "/auth/logout"):
        answer = await first.post(path)
        assert (answer.status_code, answer.json()) == SIGNED_OUT
    assert await confirm(first, old_phone.code()) == SIGNED_OUT
    assert await confirm(second, old_phone.code()) == WRONG
    fresh = ("ben@example.com", None, 0, [])
    assert await sql("SELECT email, totp_secret_enc, wrong_codes, wrong_code_times FROM owner") == [fresh]
    assert (await confirm(second, (await scanned(second, clock)).code()))[0] == 200


async def test_after_the_first_code_the_setup_is_closed_for_good(
    app: FastAPI, clock: Clock, sql: Sql, calculations: list[str]
) -> None:
    browser = await started(app)
    await confirm(browser, (await scanned(browser, clock)).code())
    before = await sql("SELECT * FROM owner")
    calculations.clear()
    for one in (browser, Browser(app)):
        answer = await one.post("/setup", BEN)
        assert (answer.status_code, answer.json()) == CLOSED
    assert await sql("SELECT * FROM owner") == before
    assert calculations == []
    assert (await browser.get("/sessions")).status_code == 200


async def test_two_starts_at_the_same_moment_make_one_owner_and_one_session(app: FastAPI, sql: Sql) -> None:
    browsers = [Browser(app), Browser(app)]
    answers = await asyncio.gather(
        *(one.post("/setup", who) for one, who in zip(browsers, (ANNA, BEN), strict=True))
    )
    assert [answer.status_code for answer in answers] == [201, 201]
    ((email,),) = await sql("SELECT email FROM owner")
    inside = [(await one.post("/security/totp")).status_code for one in browsers]
    assert inside == ([200, 401] if email == EMAIL else [401, 200])


async def test_somebody_starts_again_while_the_first_one_confirms(
    app: FastAPI, clock: Clock, sql: Sql
) -> None:
    first, second = await started(app), Browser(app)
    phone = await scanned(first, clock)
    app.state.passwords = Interrupted(lambda: second.post("/setup", BEN))
    assert await confirm(first, phone.code()) == SIGNED_OUT
    assert await sql("SELECT email, setup_finished_at FROM owner") == [("ben@example.com", None)]
    assert await sql("SELECT * FROM recovery_code") == []
    assert (await confirm(second, (await scanned(second, clock)).code()))[0] == 200


async def test_the_first_one_confirms_while_somebody_starts_again(
    app: FastAPI, clock: Clock, sql: Sql
) -> None:
    first, second = await started(app), Browser(app)
    phone = await scanned(first, clock)
    app.state.passwords = Interrupted(lambda: confirm(first, phone.code()))
    answer = await second.post("/setup", BEN)
    assert (answer.status_code, answer.json()) == CLOSED
    assert second.cookies == {}
    assert [row[0] for row in await sql("SELECT email FROM owner")] == [EMAIL]
    assert (await first.get("/sessions")).status_code == 200


async def test_a_new_key_while_an_old_code_is_confirmed(app: FastAPI, clock: Clock, sql: Sql) -> None:
    browser = await started(app)
    phone = await scanned(browser, clock)
    other_tab = browser.copy()
    app.state.passwords = Interrupted(lambda: other_tab.post("/security/totp"))
    assert await confirm(browser, phone.code()) == WRONG
    assert await is_open(app)
    assert await sql("SELECT * FROM recovery_code") == []


@pytest.mark.parametrize(
    "meanwhile", ["UPDATE session SET revoked_at = now()", "UPDATE owner SET setup_finished_at = now()"]
)
async def test_a_new_key_is_refused_when_the_setup_ends_or_starts_again_just_then(
    meanwhile: str, app: FastAPI, sql: Sql, migrator: AsyncEngine
) -> None:
    browser = await started(app)
    (answer,) = await at_the_same_moment(migrator, browser.post("/security/totp"), meanwhile=meanwhile)
    assert (answer.status_code, answer.json()) == SIGNED_OUT
    assert await sql("SELECT totp_secret_enc FROM owner") == [(None,)]


async def test_the_same_code_twice_at_the_same_moment_makes_one_set_of_codes(
    app: FastAPI, clock: Clock, sql: Sql
) -> None:
    browser = await started(app)
    code = (await scanned(browser, clock)).code()
    answers = await asyncio.gather(*(confirm(browser.copy(), code) for _ in range(3)))
    assert sorted(status for status, _ in answers) == [200, 401, 401]
    assert len(await sql("SELECT * FROM recovery_code")) == 10


async def test_with_another_server_key_it_is_an_error_and_not_a_wrong_code(
    app: FastAPI, clock: Clock
) -> None:
    browser = await started(app)
    phone = await scanned(browser, clock)
    app.state.server_key = ServerKey(SecretStr("B" * 43 + "="))
    status, body = await confirm(browser, phone.code())
    assert (status, body["code"]) == (500, "internal_error")


@pytest.mark.parametrize(
    ("field", "typed"),
    [
        ("password", "eleven-sign"),
        ("password", "p" * 201),
        ("password", "half a letter \ud800"),
        ("email", "typed"),
        ("email", "typed@exam ple.com"),
        ("email", "typed@half-a-letter.com\ud800"),
        ("email", "typed@@example.com"),
        ("email", "typed@example.com\x00"),
        ("email", "typed@example.com\r\nBcc: ben@example.com"),
        ("email", "typed@" + "e" * 249),
        # A mail program reads another address in these, or two. So no alert would ever arrive
        ("email", "typed@example,com"),
        ("email", "typed,ben@example.com"),
        ("email", "<typed@example.com>"),
        ("email", "mailto:typed@example.com"),
        ("email", "typed@example..com"),
        ("email", "typed@example.com,"),
        ("email", "typed@example.com;"),
        # On this one Python's own reader breaks
        ("email", "(typed@example.com):"),
        ("name", "typed"),
    ],
)
async def test_wrong_input_is_refused_before_anything_is_calculated(
    field: str, typed: str, app: FastAPI, sql: Sql, calculations: list[str]
) -> None:
    answer = await Browser(app).post("/setup", ANNA | {field: typed})
    assert (answer.status_code, answer.json()["code"]) == (422, "validation_failed")
    assert json.dumps(typed)[1:-1] not in answer.text and "typed" not in answer.text
    assert calculations == [] and await sql("SELECT * FROM owner") == []


@pytest.mark.parametrize("password", ["twelve signs", "p" * 200, "\U0001f511" * 200])
async def test_the_shortest_and_the_longest_password_are_fine(password: str, app: FastAPI) -> None:
    await started(app, ANNA | {"password": password})


async def test_spaces_around_the_email_are_left_out(app: FastAPI, sql: Sql) -> None:
    await started(app, ANNA | {"email": " anna@example.com "})
    assert [row[0] for row in await sql("SELECT email FROM owner")] == [EMAIL]


@pytest.mark.parametrize("code", NO_APP_CODES)
async def test_a_code_that_is_not_six_digits_from_0_to_9_is_wrong_input(
    code: str, app: FastAPI, clock: Clock
) -> None:
    browser = await started(app)
    await scanned(browser, clock)
    status, body = await confirm(browser, code)
    assert (status, body["code"]) == (422, "validation_failed")


async def test_another_website_can_not_start_the_setup(app: FastAPI, sql: Sql) -> None:
    # Without asking the server first, a browser sends from another website only text/plain or a form
    answer = await Browser(app).send("POST", "/setup", ANNA, headers={"Content-Type": "text/plain"})
    assert answer.status_code == 422
    assert await sql("SELECT * FROM owner") == []


async def test_nothing_secret_gets_into_the_log(
    app: FastAPI, clock: Clock, capsys: pytest.CaptureFixture[str]
) -> None:
    browser = await started(app)
    key = (await browser.post("/security/totp")).json()["key"]
    code = Phone(key, clock).code()
    codes = (await confirm(browser, code))[1]["recovery_codes"]
    assert isinstance(codes, list)
    await Browser(app).post("/setup", ANNA)
    log = "".join(capsys.readouterr())
    assert log.count('"request"') >= 4
    for secret in (EMAIL, "example.com", PASSWORD, key, f'"{code}"', *codes, *browser.cookies.values()):
        assert secret not in log
