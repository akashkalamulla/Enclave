"""The script with which the owner tries feature 6. Its emails go into the real test mailbox."""

import asyncio
from collections.abc import Awaitable, Callable
from functools import partial

import pytest
import try_it
from tries import lockouts, mail_worker
from tries.mailbox import Mailbox
from tries.report import Report, run_all
from tries.small_enclave import small_enclave

from enclave import body_limit
from enclave.auth import limits

pytestmark = pytest.mark.usefixtures("an_enclave_that_stays", "quick_worker")


def test_feature_6_works_from_start_to_end(
    made_up_addresses: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    code = try_it.main(["6"])
    said = capsys.readouterr().out
    assert code == 0, said
    assert "WRONG" not in said and said.count(" ok ") >= 60
    # No log is between the lines, and no password
    assert '"level"' not in said and "test password" not in said
    (address,) = made_up_addresses
    assert address in said


@pytest.mark.parametrize(
    ("part", "rule", "broken", "what_it_says"),
    [
        (lockouts.one_address, "TRIES", 6, "WRONG Number 5. The page says: Tries left: 1."),
        (
            lockouts.the_whole_account,
            "MOST_WRONG_CODES",
            11,
            "WRONG No email has come. It should be: Codes from your app are refused",
        ),
        (lockouts.very_many_addresses, "PLACES", 21, "WRONG The log has entries of 21 of them"),
    ],
)
@pytest.mark.usefixtures("made_up_addresses")
def test_a_broken_rule_is_shown(
    part: Callable[[Mailbox, Report], Awaitable[None]],
    rule: str,
    broken: int,
    what_it_says: str,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(limits, rule, broken)
    monkeypatch.setattr(mail_worker, "PATIENCE", 1.5)
    assert asyncio.run(run_all([partial(part, Mailbox())])) > 0
    said = capsys.readouterr().out
    assert what_it_says in said and "Traceback" not in said


@pytest.mark.usefixtures("made_up_addresses")
async def test_a_server_that_takes_everything_is_shown(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(body_limit, "MOST_BYTES", 10 * 1024 * 1024)
    monkeypatch.setattr(lockouts, "MUCH", 1024 * 1024)
    async with small_enclave(Report(), Mailbox()) as enclave:
        await lockouts.a_very_long_request(enclave)
    assert capsys.readouterr().out.count("WRONG The server has taken 1,024 KB") == 2
