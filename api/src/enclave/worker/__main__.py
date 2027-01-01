"""Starts the worker: python -m enclave.worker"""

import asyncio
import signal
import sys
from pathlib import Path

import structlog

import enclave
from enclave.config import SECRETS_FOLDER, WorkerSettings, load_worker_settings
from enclave.errors import log_bug
from enclave.logs import configure_logging
from enclave.worker.program import run_worker

_log = structlog.get_logger()


def main(secrets: Path = SECRETS_FOLDER) -> int:
    """It ends with 0 only when somebody stops it. After every other end, Docker starts it again."""
    settings = load_worker_settings(secrets)
    configure_logging(settings)
    # Docker sends this one. asyncio knows only the one of Ctrl+C, and then it ends everything in good order
    signal.signal(signal.SIGTERM, lambda *_: signal.raise_signal(signal.SIGINT))
    _log.info("worker_started")
    try:
        asyncio.run(_work(settings))
    except KeyboardInterrupt:
        return 0
    except Exception as bug:
        log_bug("worker_failed", bug)
    return 1


async def _work(settings: WorkerSettings) -> None:
    async with asyncio.TaskGroup() as group:
        worker = group.create_task(run_worker(settings))
        if settings.enclave_env == "dev":
            # While building: with a changed file it has to start again. Docker does that
            await _a_change_in(Path(enclave.__file__).parent)
            _log.info("code_changed")
            worker.cancel()


async def _a_change_in(folder: Path) -> None:
    def newest() -> float:
        return max(file.stat().st_mtime for file in folder.rglob("*.py"))

    at_the_start = await asyncio.to_thread(newest)
    # On Windows nobody tells Docker about a saved file, so it has to look by itself
    while await asyncio.to_thread(newest) == at_the_start:  # noqa: ASYNC110
        await asyncio.sleep(1)


if __name__ == "__main__":
    sys.exit(main())
