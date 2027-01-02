"""One shape for all errors. They never repeat what somebody typed, and never show the text of a bug."""

import hashlib
import traceback
from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from enclave.readable import ALPHABET

_log = structlog.get_logger()

_CODES = {404: "not_found", 405: "method_not_allowed"}

# They stand around every request, so they are part of every traceback and never the place of the bug
_LAYERS = ("enclave.middleware", "enclave.body_limit")


class Refused(Exception):
    """A "no" that leaves a trace: what the request wrote is saved, and then the answer goes out.

    For a refused sign-in, where the attempt, the audit event and the alert must stay in the database.
    Raise it in a route or in a check before the route. Every other error, also `Denied`,
    undoes everything that the request wrote.
    """

    def __init__(
        self,
        status: int,
        code: str,
        headers: dict[str, str] | None = None,
        *,
        tries_left: int | None = None,
        lock_seconds: int | None = None,
    ) -> None:
        super().__init__(code)
        self.status = status
        self.body = ErrorBody(code=code, tries_left=tries_left, lock_seconds=lock_seconds)
        self.headers = headers or {}


class Denied(HTTPException):
    """A "no" that leaves nothing behind: what the request wrote is undone."""

    def __init__(self, status: int, code: str, headers: dict[str, str] | None = None) -> None:
        super().__init__(status, headers=headers)
        self.code = code


class Busy(Denied):
    """The server has too much to do. The browser may ask again after two seconds."""

    def __init__(self) -> None:
        super().__init__(503, "busy", {"Retry-After": "2"})


class FieldError(BaseModel):
    loc: list[str | int]
    type: str


class ErrorBody(BaseModel):
    """Empty fields are left out of the answer."""

    code: str
    ref: str | None = None
    fields: list[FieldError] | None = None
    # After a wrong sign-in: how many tries this address still has, and how long the next lock lasts.
    # Without one left: how long it is still locked
    tries_left: int | None = None
    lock_seconds: int | None = None


def may_answer(*statuses: int) -> dict[int | str, dict[str, Any]]:
    """For the `responses` of a route, so the list of all routes names these errors and their shape.

    A route with input needs the 422. Without it, FastAPI writes a shape into the list that we never send.
    """
    return {status: {"model": ErrorBody} for status in statuses}


def error_answer(status: int, body: ErrorBody) -> JSONResponse:
    return JSONResponse(body.model_dump(exclude_none=True), status_code=status)


def error_place(exc: BaseException) -> str:
    """Where the bug is, like "enclave.health:healthz": the last function inside enclave,
    or the last one at all when none is."""
    return _spot(exc)[0]


def _spot(exc: BaseException) -> tuple[str, int | None]:
    """The place, and the line in that function."""
    spots = [
        (str(frame.f_globals.get("__name__")), frame.f_code.co_qualname, line)
        for frame, line in traceback.walk_tb(exc.__traceback__)
    ]
    if not spots:
        return "unknown", None
    own = [spot for spot in spots if spot[0].startswith("enclave.") and spot[0] not in _LAYERS]
    module, function, line = (own or spots)[-1]
    return f"{module}:{function}", line


def error_ref(exc: BaseException) -> str:
    """The code of a bug, like "E-7Q4K". It comes from the type and the place, not from the text or the line.
    So the same bug keeps its code in the next version."""
    exc = _itself(exc)
    kind = f"{type(exc).__module__}.{type(exc).__qualname__}"
    digest = hashlib.sha256(f"{kind}@{error_place(exc)}".encode()).digest()
    number = int.from_bytes(digest[:4])
    return "E-" + "".join(ALPHABET[(number >> shift) & 31] for shift in (15, 10, 5, 0))


def log_bug(event: str, exc: BaseException) -> str:
    """Write a bug into the log, and return its code. The text of the bug stays out of `prod`."""
    exc = _itself(exc)
    ref = error_ref(exc)
    place, line = _spot(exc)
    _log.error(event, ref=ref, kind=type(exc).__name__, place=place, line=line, exc_info=exc)
    return ref


def _itself(exc: BaseException) -> BaseException:
    """Without the groups around it. A task group packs every error into one, also a single error."""
    while isinstance(exc, BaseExceptionGroup) and len(exc.exceptions) == 1:
        exc = exc.exceptions[0]
    return exc


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    async def known(request: Request, exc: HTTPException) -> JSONResponse:
        code = exc.code if isinstance(exc, Denied) else _CODES.get(exc.status_code, "http_error")
        answer = error_answer(exc.status_code, ErrorBody(code=code))
        answer.headers.update(exc.headers or {})
        return answer

    @app.exception_handler(Refused)
    async def refused(request: Request, exc: Refused) -> JSONResponse:
        answer = error_answer(exc.status, exc.body)
        answer.headers.update(exc.headers)
        return answer

    @app.exception_handler(RequestValidationError)
    async def wrong_input(request: Request, exc: RequestValidationError) -> JSONResponse:
        fields = [_field_error(list(one["loc"]), one["type"]) for one in exc.errors()]
        return error_answer(422, ErrorBody(code="validation_failed", fields=fields))


def _field_error(loc: list[str | int], kind: str) -> FieldError:
    # The last part is then the name of a field that we don't know, so somebody typed it
    return FieldError(loc=loc[:-1] if kind == "extra_forbidden" else loc, type=kind)
