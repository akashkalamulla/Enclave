"""Steps that the tests of signing in share."""

from typing import Any

from browser import Browser
from helpers import EMAIL, PASSWORD, Sql

# The status and the body
type Answer = tuple[int, dict[str, Any]]

NO: Answer = (401, {"code": "wrong_sign_in"})
DONE: Answer = (200, {"next": "done"})
NEW_PASSWORD: Answer = (200, {"next": "new_password"})


async def sign_in(browser: Browser, code: str, *, email: str = EMAIL, password: str = PASSWORD) -> Answer:
    """With a code from the app."""
    answer = await browser.post("/auth/password", {"email": email, "password": password, "code": code})
    return answer.status_code, answer.json()


async def recover(browser: Browser, code: str, *, email: str = EMAIL, password: str = PASSWORD) -> Answer:
    """With a recovery code."""
    answer = await browser.post(
        "/auth/recovery-code", {"email": email, "password": password, "recovery_code": code}
    )
    return answer.status_code, answer.json()


async def is_in(browser: Browser) -> bool:
    return (await browser.get("/sessions")).status_code == 200


async def counted(sql: Sql) -> tuple[int, bool]:
    """The wrong codes in a row, and if the tripwire has fired."""
    ((wrong_codes, must_change),) = await sql("SELECT wrong_codes, must_change_password FROM owner")
    return wrong_codes, must_change


async def reasons(sql: Sql) -> list[str | None]:
    """Why each try was refused, the oldest first. None: it was not."""
    return [row[0] for row in await sql("SELECT reason FROM login_attempt ORDER BY created_at")]
