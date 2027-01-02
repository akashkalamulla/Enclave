"""What the page Security shows about the rules of today."""

from browser import Browser
from fakes.phone import Phone
from fastapi import FastAPI
from signing_in import DONE, recover, sign_in


async def test_it_says_how_many_codes_are_left_and_when_an_address_is_locked(
    app: FastAPI, phone: Phone, recovery_codes: list[str]
) -> None:
    browser = Browser(app)
    assert await sign_in(browser, phone.code()) == DONE
    # Nothing about countries or Tor: nobody checks them yet (D39)
    rules = {"tries_until_lock": 5, "lock_seconds": [900, 3600, 86400]}
    assert (await browser.get("/security")).json() == {"recovery_codes_left": 10, **rules}
    await recover(Browser(app), recovery_codes[0])
    assert (await browser.get("/security")).json() == {"recovery_codes_left": 9, **rules}
