"""The script with which the owner tries feature 5. Its emails go into the real test mailbox."""

import asyncio
from collections.abc import Iterator

import httpx2
import pytest
import try_it
from pydantic import SecretStr
from tries import alerts
from tries.mailbox import API

from enclave import live
from enclave.alerts.letters import Letter
from enclave.alerts.mail import MailServer
from enclave.alerts.sending import Sent
from enclave.worker import postman, program

pytestmark = pytest.mark.usefixtures("an_enclave_that_stays")

SOMEBODY_ELSE = "somebody-else@example.com"
SUBJECTS = [
    "Enclave is set up",
    "Wrong sign-in",
    "10 wrong sign-ins",
    "A recovery code was used",
    "Wrong sign-in",
    "Your right password, with a wrong code",
    "Somebody has your password",
    "New sign-in",
    "Your password was changed",
    "Your right password, with a wrong code",
]


@pytest.fixture(autouse=True)
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    """The worker looks all the time, so the script waits less. The owner sees it with the real times."""
    monkeypatch.setattr(postman, "LOOK_SECONDS", 0.2)
    monkeypatch.setattr(program, "TICK_SECONDS", 0.2)
    monkeypatch.setattr(alerts, "UNTIL_THE_NEXT_LOOK", 0.5)
    monkeypatch.setattr(alerts, "A_MOMENT", 0.8)


@pytest.fixture(autouse=True)
def addresses(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    """Each run of the script takes a new one. At the end, all emails of these tests are deleted again:
    it is the owner's own test mailbox."""
    taken: list[str] = []
    real = alerts.new_address

    def noted() -> str:
        taken.append(real())
        return taken[-1]

    monkeypatch.setattr(alerts, "new_address", noted)
    yield taken
    for address in (*taken, SOMEBODY_ELSE):
        httpx2.delete(f"{API}search", params={"query": f'to:"{address}"'}).raise_for_status()


def emails_to(address: str) -> list[dict[str, object]]:
    """The oldest first."""
    found = httpx2.get(f"{API}search", params={"query": f'to:"{address}"'}).raise_for_status()
    messages: list[dict[str, object]] = found.json()["messages"]
    return messages[::-1]


def test_feature_5_works_again_and_again(addresses: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    async def send_a_strange_one() -> None:
        async with MailServer(SecretStr("smtp://mailpit:1025")).line() as line:
            await line.send(Letter("Enclave is set up", "Not for you", "<1@strange.invalid>"), SOMEBODY_ELSE)

    asyncio.run(send_a_strange_one())
    for run in range(2):
        code = try_it.main(["5"])
        said = capsys.readouterr().out
        assert code == 0, said
        assert "WRONG" not in said and said.count(" ok ") >= 25
        # No log is between the lines, and no password
        assert '"level"' not in said and "test password" not in said
        assert addresses[run] in said
        found = emails_to(addresses[run])
        assert [one["Subject"] for one in found] == SUBJECTS
        # The script has read them, but for the owner they are still new
        assert not any(one["Read"] for one in found)
    assert len(set(addresses)) == 2
    assert len(emails_to(SOMEBODY_ELSE)) == 1


def test_a_worker_that_sends_nothing_is_shown(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def sends_nothing(parts: object) -> Sent:
        return Sent(delivered=0, failed=0)

    monkeypatch.setattr(postman, "deliver_alerts", sends_nothing)
    monkeypatch.setattr(alerts, "PATIENCE", 0.2)
    assert try_it.main(["5"]) == 1
    said = capsys.readouterr().out
    assert said.count("WRONG No email has come.") == len(SUBJECTS) and "Traceback" not in said


def test_a_page_that_hears_nothing_is_shown(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(live.Hub, "_tell", lambda *_: None)
    monkeypatch.setattr("page.SOON", 0.5)
    assert try_it.main(["5"]) == 1
    said = capsys.readouterr().out
    assert "WRONG" in said and "The page has heard nothing" in said and "Traceback" not in said


def test_an_email_too_many_is_shown(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without the 15 minutes, each wrong sign-in makes an email of its own."""
    monkeypatch.setattr("enclave.alerts.due.collected_as", lambda told: None)
    assert try_it.main(["5"]) == 1
    said = capsys.readouterr().out
    assert "WRONG An email that should not come now: Wrong sign-in" in said and "Traceback" not in said
