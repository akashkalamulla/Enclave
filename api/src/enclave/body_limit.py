"""How long a request may be. The server reads a whole request into its memory. So without a limit, one
stranger could fill it, also without a sign-in (D39)."""

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from enclave.errors import Denied, ErrorBody, error_answer

# Much more than any form needs. Only the chunks of an upload need a larger limit of their own (feature 12)
MOST_BYTES = 64 * 1024

_REFUSAL = (413, "too_large")


class BodyLimit:
    """A layer around all routes. No route ever gets more than `MOST_BYTES`.

    Who says a larger size is refused before anything is read. But nobody has to say one, and it can be
    wrong. So the bytes are counted too, while a route reads them.
    """

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        if _stated_size(scope) > MOST_BYTES:
            status, code = _REFUSAL
            await error_answer(status, ErrorBody(code=code))(scope, receive, send)
            return

        taken = 0

        async def receive_at_most() -> Message:
            nonlocal taken
            message = await receive()
            taken += len(message.get("body", b""))
            if taken > MOST_BYTES:
                raise Denied(*_REFUSAL)
            return message

        await self._app(scope, receive_at_most, send)


def _stated_size(scope: Scope) -> int:
    stated = Headers(scope=scope).get("content-length", "")
    return int(stated) if stated.isdecimal() else 0
