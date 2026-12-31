"""The health check: can the server work right now?"""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from typing import Literal

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel

type Check = Callable[[], Awaitable[bool]]

router = APIRouter()


class HealthBody(BaseModel):
    """What everybody may see. It never says which part is broken."""

    status: Literal["ok", "not ok"]
    version: str


def overall(results: Sequence[bool]) -> Literal["ok", "not ok"]:
    """Make one word out of the answers of all parts."""
    # TODO(human): this piece is yours, about 2 lines.
    # `results` has one answer for each part, for example [True, True, False].
    # Give back "ok" when every part works, and "not ok" when one part does not.
    # Hint: Python has a word that asks if everything in a list is true.
    # Think about this: what is right when the list is empty?
    raise NotImplementedError("overall() is not written yet")


async def run_checks(checks: Sequence[Check], seconds: float = 2.0) -> list[bool]:
    """Ask all parts at the same time. A part that breaks or takes too long does not work."""

    async def ask(check: Check) -> bool:
        try:
            async with asyncio.timeout(seconds):
                return await check()
        except Exception:
            return False

    return list(await asyncio.gather(*(ask(check) for check in checks)))


@router.get("/healthz")
async def healthz(request: Request, response: Response) -> HealthBody:
    word = overall(await run_checks(request.app.state.health_checks))
    if word != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthBody(status=word, version=request.app.state.settings.enclave_version)
