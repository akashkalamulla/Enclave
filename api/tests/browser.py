"""Plays the part of the owner's browser (D31). It keeps the cookies and sends them back, like a real one.

A normal client can't do this here: it does not send a `Secure` cookie over http. Real browsers do it on
localhost. So the cookie of the server stays as strict as it is, and this browser also checks that it is.
"""

import json
import ssl
from collections.abc import Mapping
from http.cookies import Morsel, SimpleCookie
from ipaddress import IPv4Network

import httpx2
from fastapi import FastAPI

SESSION_COOKIE = "__Host-enclave"
CSRF_COOKIE = "__Host-enclave_csrf"

# A network that is only for measuring. Nobody in the internet has an address in it
_ADDRESSES = IPv4Network("198.18.0.0/15").hosts()

# Made only once, like in a real browser: it reads a few hundred certificates from the disk
_CERTIFICATES = ssl.create_default_context()
# A real browser waits even longer. With very many strangers in the line, an answer can take a while
_PATIENCE_SECONDS = 30


class WeakCookie(AssertionError):
    """A real browser would take it too. But then somebody else could read it or use it."""


class Browser:
    """`server` is the app itself, or the address of one that runs. `ip` is where the browser comes from.
    Without one, it gets an address that no other browser has.

    To the server it looks as if this PC asks for somebody else, as Caddy does.
    """

    def __init__(self, server: FastAPI | str, ip: str | None = None) -> None:
        self._server = server
        self.ip = ip or str(next(_ADDRESSES))
        self.cookies: dict[str, str] = {}

    async def get(self, path: str) -> httpx2.Response:
        return await self.send("GET", path)

    async def post(self, path: str, body: object = None) -> httpx2.Response:
        return await self.send("POST", path, body)

    async def put(self, path: str, body: object = None) -> httpx2.Response:
        return await self.send("PUT", path, body)

    async def send(
        self, method: str, path: str, body: object = None, headers: Mapping[str, str] | None = None
    ) -> httpx2.Response:
        """Like the page: it reads the second cookie and sends it as a header. `headers` can change that."""
        own = {"Cookie": self.cookie_header(), "X-Forwarded-For": self.ip}
        if CSRF_COOKIE in self.cookies:
            own["X-CSRF-Token"] = self.cookies[CSRF_COOKIE]
        content = None
        if body is not None:
            own["Content-Type"] = "application/json"
            # Like a browser, this also writes half a letter (\ud800), which no other text format takes
            content = json.dumps(body)
        sent = {name.encode(): value.encode() for name, value in {**own, **(headers or {})}.items()}
        async with self._client() as client:
            answer = await client.request(method, f"/api/v1{path}", content=content, headers=sent)
        for line in answer.headers.get_list("set-cookie"):
            self._keep(line)
        return answer

    def cookie_header(self) -> str:
        """What a browser sends with everything, also when it opens a live line."""
        return "; ".join(f"{name}={value}" for name, value in self.cookies.items())

    def copy(self) -> Browser:
        """A thief with the same cookies, or the same browser a moment ago."""
        other = Browser(self._server, self.ip)
        other.cookies = dict(self.cookies)
        return other

    def _client(self) -> httpx2.AsyncClient:
        if isinstance(self._server, str):
            return httpx2.AsyncClient(base_url=self._server, verify=_CERTIFICATES, timeout=_PATIENCE_SECONDS)
        return httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=self._server), base_url="http://enclave.test"
        )

    def _keep(self, line: str) -> None:
        for name, cookie in SimpleCookie(line).items():
            _check(name, cookie)
            if cookie["max-age"] == "0":
                self.cookies.pop(name, None)
            else:
                self.cookies[name] = cookie.value


def _check(name: str, cookie: Morsel[str]) -> None:
    wrong = []
    if not cookie["secure"]:
        wrong.append("it has no Secure")
    if cookie["samesite"].lower() != "strict":
        wrong.append("it has no SameSite=Strict")
    if cookie["path"] != "/" or cookie["domain"] or not name.startswith("__Host-"):
        wrong.append("it is not only for this one address (__Host-, Path=/, no Domain)")
    # The page must read the second cookie, so that one is the only exception
    if not cookie["httponly"] and name != CSRF_COOKIE:
        wrong.append("a script can read it (no HttpOnly)")
    if wrong:
        raise WeakCookie(f"{name}: {', '.join(wrong)}")
