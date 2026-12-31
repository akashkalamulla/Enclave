"""What happens around every request: headers, one line in the log, and a code for every bug."""

import secrets
import time

import structlog
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from enclave import health
from enclave.errors import ErrorBody, error_answer, error_line, error_place, error_ref

_log = structlog.get_logger()


class AnswerMiddleware:
    """The outermost layer. It catches a bug itself: uvicorn would write its full text into the log."""

    def __init__(self, app: ASGIApp, *, version: str) -> None:
        self._app = app
        self._version = version

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        started = time.perf_counter()
        status: int | None = None

        async def send_with_headers(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = MutableHeaders(scope=message)
                headers["X-Enclave-Version"] = self._version
                headers["Cache-Control"] = "no-store"
            await send(message)

        with structlog.contextvars.bound_contextvars(request=secrets.token_hex(4)):
            try:
                await self._app(scope, receive, send_with_headers)
            except Exception as exc:
                ref = error_ref(exc)
                _log.error(
                    "request_failed",
                    ref=ref,
                    kind=type(exc).__name__,
                    place=error_place(exc),
                    line=error_line(exc),
                    exc_info=exc,
                )
                if status is not None:
                    # A part of the answer is already sent, so it is too late for another one
                    raise
                answer = error_answer(500, ErrorBody(code="internal_error", ref=ref))
                await answer(scope, receive, send_with_headers)
            finally:
                if not (scope.get("endpoint") is health.healthz and status == 200):
                    _log.info(
                        "request",
                        method=scope["method"],
                        # The pattern, never the real address: that one can hold a name
                        route=getattr(scope.get("route"), "path", None),
                        status=status,
                        ms=round((time.perf_counter() - started) * 1000),
                    )
