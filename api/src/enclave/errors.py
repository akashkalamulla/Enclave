"""One shape for all errors. They never repeat what somebody typed, and never show the text of a bug."""

import hashlib
import traceback

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

# No I, L, O, U: easy to read out loud
_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"

_CODES = {404: "not_found", 405: "method_not_allowed", 503: "busy"}

# It catches every bug, so it is part of every traceback and never the place of the bug
_CATCHER = "enclave.middleware"


class Refused(Exception):
    """A "no" that leaves a trace: what the request wrote is saved, and then the answer goes out.

    For a refused sign-in, where the attempt, the audit event and the alert must stay in the database.
    Raise it in a route or in a check before the route. Every other error, also HTTPException,
    undoes everything that the request wrote.
    """

    def __init__(self, status: int, code: str) -> None:
        super().__init__(code)
        self.status = status
        self.code = code


class Busy(HTTPException):
    """The server has too much to do. The browser may ask again after two seconds."""

    def __init__(self) -> None:
        super().__init__(503, headers={"Retry-After": "2"})


class FieldError(BaseModel):
    loc: list[str | int]
    type: str


class ErrorBody(BaseModel):
    """Empty fields are left out of the answer."""

    code: str
    ref: str | None = None
    fields: list[FieldError] | None = None


def error_answer(status: int, body: ErrorBody) -> JSONResponse:
    return JSONResponse(body.model_dump(exclude_none=True), status_code=status)


def error_place(exc: BaseException) -> str:
    """Where the bug is, like "enclave.health:healthz": the last function inside enclave,
    or the last one at all when none is."""
    return _spot(exc)[0]


def error_line(exc: BaseException) -> int | None:
    """The line in that function."""
    return _spot(exc)[1]


def _spot(exc: BaseException) -> tuple[str, int | None]:
    spots = [
        (str(frame.f_globals.get("__name__")), frame.f_code.co_qualname, line)
        for frame, line in traceback.walk_tb(exc.__traceback__)
    ]
    if not spots:
        return "unknown", None
    own = [spot for spot in spots if spot[0].startswith("enclave.") and spot[0] != _CATCHER]
    module, function, line = (own or spots)[-1]
    return f"{module}:{function}", line


def error_ref(exc: BaseException) -> str:
    """The code of a bug, like "E-7Q4K". It comes from the type and the place, not from the text or the line.
    So the same bug keeps its code in the next version."""
    kind = f"{type(exc).__module__}.{type(exc).__qualname__}"
    digest = hashlib.sha256(f"{kind}@{error_place(exc)}".encode()).digest()
    number = int.from_bytes(digest[:4])
    return "E-" + "".join(_ALPHABET[(number >> shift) & 31] for shift in (15, 10, 5, 0))


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    async def known(request: Request, exc: HTTPException) -> JSONResponse:
        answer = error_answer(exc.status_code, ErrorBody(code=_CODES.get(exc.status_code, "http_error")))
        answer.headers.update(exc.headers or {})
        return answer

    @app.exception_handler(Refused)
    async def refused(request: Request, exc: Refused) -> JSONResponse:
        return error_answer(exc.status, ErrorBody(code=exc.code))

    @app.exception_handler(RequestValidationError)
    async def wrong_input(request: Request, exc: RequestValidationError) -> JSONResponse:
        fields = [_field_error(list(one["loc"]), one["type"]) for one in exc.errors()]
        return error_answer(422, ErrorBody(code="validation_failed", fields=fields))


def _field_error(loc: list[str | int], kind: str) -> FieldError:
    # The last part is then the name of a field that we don't know, so somebody typed it
    return FieldError(loc=loc[:-1] if kind == "extra_forbidden" else loc, type=kind)
