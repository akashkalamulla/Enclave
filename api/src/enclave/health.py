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
    # An empty list counts as "ok": no part is broken
    return "ok" if all(results) else "not ok"


async def run_checks(checks: Sequence[Check], seconds: float = 2.0) -> list[bool]:
    """Ask all parts at the same time. A part that breaks or takes too long does not work."""

    async def ask(check: Check) -> bool:
        try:
            return await check()
        except Exception:
            return False

    if not checks:
        return []
    tasks = [asyncio.create_task(ask(check)) for check in checks]
    try:
        done, _ = await asyncio.wait(tasks, timeout=seconds)
        return [task in done and task.result() for task in tasks]
    finally:
        # Told to stop, but not waited for: a connection that hangs also takes its time to close
        for task in tasks:
            task.cancel()


@router.get("/healthz", responses={503: {"model": HealthBody, "description": "Not healthy"}})
async def healthz(request: Request, response: Response) -> HealthBody:
    word = overall(await run_checks(request.app.state.health_checks))
    if word != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthBody(status=word, version=request.app.state.settings.enclave_version)
