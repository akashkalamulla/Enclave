"""A worker for tests. It uses only the test database, the Redis for tests and a fake mail server."""

import asyncio
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager, suppress
from datetime import datetime
from zoneinfo import ZoneInfo

import database
import redis_server
from helpers import SETTINGS
from pydantic import SecretStr

from enclave.config import WorkerSettings
from enclave.worker.clock import TimedWork
from enclave.worker.program import run_worker


def worker_settings(mail_port: int) -> WorkerSettings:
    return WorkerSettings(
        enclave_env="prod",
        enclave_version=SETTINGS.enclave_version,
        db_app_url=database.address("db_app_url"),
        redis_url=redis_server.address(),
        smtp_url=SecretStr(f"smtp://127.0.0.1:{mail_port}"),
        owner_timezone=ZoneInfo("Asia/Colombo"),
    )


@asynccontextmanager
async def running_worker(
    settings: WorkerSettings, now: Callable[[], datetime], more: Sequence[TimedWork] = ()
) -> AsyncIterator[None]:
    """It works as long as the block lasts. An error in here means that it has ended by itself."""
    worker = asyncio.create_task(run_worker(settings, now, more))
    try:
        yield
    finally:
        worker.cancel()
        with suppress(asyncio.CancelledError):
            await worker
