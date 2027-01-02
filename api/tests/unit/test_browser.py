"""The test browser guards the rules of the cookie, so it has tests of its own."""

import pytest
from browser import Browser, WeakCookie
from fastapi import FastAPI, Request, Response

from enclave.ip import VisitorIp

GOOD = "__Host-enclave=token; Path=/; Secure; HttpOnly; SameSite=strict; Max-Age=60"


def a_server(cookie: str) -> FastAPI:
    app = FastAPI()

    @app.get("/api/v1/cookie")
    async def give(response: Response) -> None:
        response.headers.append("set-cookie", cookie)

    @app.post("/api/v1/seen")
    async def seen(request: Request) -> dict[str, str]:
        return {"csrf": request.headers.get("x-csrf-token", ""), **request.cookies}

    @app.get("/api/v1/who")
    async def who(ip: VisitorIp) -> str:
        return ip

    return app


async def test_it_sends_back_what_it_got_and_forgets_what_is_deleted() -> None:
    browser = Browser(a_server(GOOD))
    await browser.get("/cookie")
    assert (await browser.post("/seen")).json() == {"csrf": "", "__Host-enclave": "token"}
    browser._keep("__Host-enclave_csrf=value; Path=/; Secure; SameSite=strict")
    assert (await browser.post("/seen")).json()["csrf"] == "value"
    browser._keep(GOOD.replace("Max-Age=60", "Max-Age=0"))
    assert browser.cookies.keys() == {"__Host-enclave_csrf"}


@pytest.mark.parametrize("missing", ["; Secure", "; HttpOnly", "; SameSite=strict", "; Path=/", "__Host-"])
async def test_it_does_not_take_a_weak_cookie(missing: str) -> None:
    with pytest.raises(WeakCookie):
        await Browser(a_server(GOOD.replace(missing, ""))).get("/cookie")


async def test_each_one_has_an_address_of_its_own() -> None:
    """Otherwise five wrong tries of one test would lock out the next one."""
    server = a_server(GOOD)
    first = Browser(server)
    browsers = [first, Browser(server), Browser(server, "203.0.113.7")]
    seen = [(await one.get("/who")).json() for one in browsers]
    assert len(set(seen)) == 3
    assert seen[2] == "203.0.113.7"
    assert (await first.copy().get("/who")).json() == seen[0]


async def test_it_does_not_take_a_cookie_for_other_addresses_too() -> None:
    with pytest.raises(WeakCookie):
        await Browser(a_server(f"{GOOD}; Domain=enclave.test")).get("/cookie")
