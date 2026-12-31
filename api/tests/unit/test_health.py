import asyncio
import time

import pytest
from helpers import SETTINGS, get

from enclave.health import Check, overall, run_checks
from enclave.main import create_app


async def yes() -> bool:
    return True


async def no() -> bool:
    return False


async def breaks() -> bool:
    raise OSError("no connection for user anna")


async def never() -> bool:
    await asyncio.sleep(60)
    return True


async def does_not_let_go() -> bool:
    try:
        await asyncio.sleep(60)
    finally:
        # Like a connection to a database that hangs: also closing it takes time
        await asyncio.sleep(60)
    return True


@pytest.mark.parametrize(
    ("results", "word"),
    [([], "ok"), ([True, True], "ok"), ([True, False], "not ok"), ([False, True], "not ok")],
)
def test_overall(results: list[bool], word: str) -> None:
    assert overall(results) == word


async def test_all_parts_are_asked_at_the_same_time() -> None:
    both_are_here = asyncio.Barrier(2)

    async def waits_for_the_other() -> bool:
        await both_are_here.wait()
        return True

    assert await run_checks([waits_for_the_other, waits_for_the_other], seconds=1) == [True, True]


async def test_everything_is_fine() -> None:
    answer = await get(create_app(SETTINGS, checks=[yes]), "/api/v1/healthz")
    assert (answer.status_code, answer.json()) == (200, {"status": "ok", "version": "0.1.0"})


@pytest.mark.parametrize("bad", [no, breaks, never, does_not_let_go])
async def test_one_bad_part_and_no_word_about_which(bad: Check) -> None:
    start = time.monotonic()
    answer = await get(create_app(SETTINGS, checks=[yes, bad]), "/api/v1/healthz")
    assert (answer.status_code, answer.json()) == (503, {"status": "not ok", "version": "0.1.0"})
    assert time.monotonic() - start < 3


@pytest.mark.parametrize("url", ["/docs", "/redoc", "/openapi.json"])
async def test_the_server_does_not_show_its_own_plan(url: str) -> None:
    answer = await get(create_app(SETTINGS), url)
    assert answer.status_code == 404
