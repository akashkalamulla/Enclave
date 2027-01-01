"""What happens around every request and every live line: headers, one line in the log, and a code for
every bug."""

import secrets
import time

import structlog
from fastapi import status
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from enclave import health
from enclave.errors import ErrorBody, error_answer, log_bug

_log = structlog.get_logger()


class AnswerMiddleware:
    """The outermost layer. It catches a bug itself: uvicorn would write its full text into the log."""

    def __init__(self, app: ASGIApp, *, version: str) -> None:
        self._app = app
        self._version = version

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self._app(scope, receive, send)
            return

        started = time.perf_counter()
        # For a live line that we have closed, it is the reason in the end
        answered: int | None = None

        async def send_with_headers(message: Message) -> None:
            nonlocal answered
            match message["type"]:
                case "http.response.start" | "websocket.http.response.start":
                    answered = message["status"]
                    headers = MutableHeaders(scope=message)
                    headers["X-Enclave-Version"] = self._version
                    headers["Cache-Control"] = "no-store"
                case "websocket.accept":
                    answered = status.HTTP_101_SWITCHING_PROTOCOLS
                case "websocket.close":
                    answered = message["code"]
            await send(message)

        with structlog.contextvars.bound_contextvars(request=secrets.token_hex(4)):
            try:
                await self._app(scope, receive, send_with_headers)
            except Exception as exc:
                ref = log_bug("request_failed", exc)
                if answered is None:
                    answer = error_answer(500, ErrorBody(code="internal_error", ref=ref))
                    await answer(scope, receive, send_with_headers)
                elif answered == status.HTTP_101_SWITCHING_PROTOCOLS:
                    close = {"type": "websocket.close", "code": status.WS_1011_INTERNAL_ERROR, "reason": ref}
                    await send_with_headers(close)
                else:
                    # A part of the answer is already sent, so it is too late for another one
                    raise
            finally:
                if not (scope.get("endpoint") is health.healthz and answered == 200):
                    _log.info(
                        "request",
                        method=scope.get("method", "WS"),
                        # The pattern, never the real address: that one can hold a name
                        route=getattr(scope.get("route"), "path", None),
                        status=answered,
                        ms=round((time.perf_counter() - started) * 1000),
                    )
