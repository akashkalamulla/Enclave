"""A request has a longest size, also when it does not say how long it is. The server reads a whole request
into its memory. So without a limit, one stranger could fill it (D39)."""

from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx2
import pytest
from fastapi import FastAPI
from helpers import SETTINGS
from starlette.types import Message

from enclave.body_limit import MOST_BYTES
from enclave.main import create_app

TOO_LARGE = {"code": "too_large"}
MB = 1024 * 1024


async def in_parts(size: int) -> AsyncIterator[bytes]:
    """A request that comes in parts says nothing about its size."""
    for start in range(0, size, 10_000):
        yield b" " * min(10_000, size - start)


def in_one_piece(size: int) -> bytes:
    return b" " * size


async def sent(
    app: FastAPI, method: str, path: str, content: bytes | AsyncIterator[bytes], **headers: str
) -> httpx2.Response:
    transport = httpx2.ASGITransport(app=app)
    async with httpx2.AsyncClient(transport=transport, base_url="http://enclave.test/api/v1") as client:
        return await client.request(
            method, path, content=content, headers={"Content-Type": "application/json", **headers}
        )


@pytest.mark.parametrize("content", [in_one_piece, in_parts])
async def test_exactly_as_long_as_allowed_gets_in_and_one_more_does_not(
    content: Callable[[int], bytes | AsyncIterator[bytes]],
) -> None:
    app = create_app(SETTINGS)
    # Somebody has read it: so many spaces are no JSON
    assert MOST_BYTES == 65_536
    assert (await sent(app, "POST", "/auth/password", content(MOST_BYTES))).status_code == 422
    answer = await sent(app, "POST", "/auth/password", content(MOST_BYTES + 1))
    assert (answer.status_code, answer.json()) == (413, TOO_LARGE)
    assert answer.headers["x-enclave-version"] == "0.1.0"


async def test_a_wrong_size_does_not_help() -> None:
    answer = await sent(
        create_app(SETTINGS), "POST", "/auth/password", in_parts(MB), **{"Content-Length": "10"}
    )
    assert (answer.status_code, answer.json()) == (413, TOO_LARGE)


async def call(app: FastAPI, receive: Callable[[], Any], **headers: str) -> list[Message]:
    """Without a client in between, so the test sees each time that the server asks for more."""
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "path": "/api/v1/auth/password",
        "raw_path": b"/api/v1/auth/password",
        "query_string": b"",
        "root_path": "",
        "scheme": "http",
        "server": ("enclave.test", 80),
        "client": ("127.0.0.1", 1234),
        "headers": [(b"content-type", b"application/json")]
        + [(name.replace("_", "-").encode(), value.encode()) for name, value in headers.items()],
    }
    answers: list[Message] = []

    async def send(message: Message) -> None:
        answers.append(message)

    await app(scope, receive, send)
    return answers


async def test_50_mb_are_refused_before_the_first_byte_is_read() -> None:
    async def receive() -> Message:
        pytest.fail("the server asks for it")

    answers = await call(create_app(SETTINGS), receive, content_length=str(50 * MB))
    assert answers[0]["status"] == 413


async def test_after_the_limit_the_server_asks_for_nothing_more() -> None:
    asked = 0

    async def receive() -> Message:
        nonlocal asked
        asked += 1
        if asked > 10:
            pytest.fail("the server still asks for more")
        return {"type": "http.request", "body": b" " * 16_384, "more_body": True}

    answers = await call(create_app(SETTINGS), receive)
    assert answers[0]["status"] == 413
    # Four of these parts are exactly as long as allowed
    assert asked == 5


async def test_every_route_refuses_it_in_the_same_way(capsys: pytest.CaptureFixture[str]) -> None:
    """Also one that does not exist, and one that takes no body at all."""
    app = create_app(SETTINGS)
    routes = [
        (method.upper(), path) for path, methods in app.openapi()["paths"].items() for method in methods
    ]
    assert ("POST", "/api/v1/auth/logout") in routes
    for method, path in [*routes, ("GET", "/api/v1/nothing")]:
        answer = await sent(app, method, path.removeprefix("/api/v1"), in_one_piece(MOST_BYTES + 1))
        assert (answer.status_code, answer.json()) == (413, TOO_LARGE), (method, path)
    assert "request_failed" not in capsys.readouterr().out


@pytest.mark.parametrize(
    ("method", "path", "status"),
    [("POST", "/auth/logout", 401), ("GET", "/nothing", 404), ("GET", "/healthz", 200)],
)
async def test_a_route_that_reads_nothing_answers_as_always(
    method: str, path: str, status: int, capsys: pytest.CaptureFixture[str]
) -> None:
    """Without a stated size nobody knows that it is too long, and nobody has to: it is not read."""
    answer = await sent(create_app(SETTINGS, checks=[]), method, path, in_parts(MB))
    assert answer.status_code == status
    assert "request_failed" not in capsys.readouterr().out
