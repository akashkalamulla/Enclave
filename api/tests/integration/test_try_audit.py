import asyncio
import re
from collections.abc import Iterator
from threading import Thread

import database
import pytest
import try_it
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from tries import audit, looking

from enclave import audit as real_audit
from enclave.db import make_engine

COMMAND = re.compile(r'^ +docker compose exec postgres psql -U enclave -d enclave_test -c "([^"]+)"$', re.M)


class SecondWindow(audit.Hands):
    """An owner who types every command that the script has shown, one after the other."""

    def __init__(self, capsys: pytest.CaptureFixture[str]) -> None:
        self._capsys = capsys
        self.said = ""
        self.results: list[str] = []
        self.changes: list[str] | None = None

    def press_enter(self, words: str) -> None:
        self.said += self._capsys.readouterr().out
        commands = COMMAND.findall(self.said) if self.changes is None else [self.changes.pop(0)]
        # The script has a loop of its own, and it waits for these hands
        window = Thread(target=lambda: asyncio.run(self._type(commands)))
        window.start()
        window.join()

    async def _type(self, commands: list[str]) -> None:
        engine = make_engine(database.address("db_migrate_url"))
        for command in commands:
            try:
                async with engine.begin() as connection:
                    for one in command.split(";"):
                        await connection.execute(text(one))
                self.results.append("done")
            except DBAPIError as error:
                self.results.append("refused" if "stays as it is" in str(error) else str(error))
        await engine.dispose()


@pytest.fixture(autouse=True)
def only_the_test_database(_migrated: None, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Here the script gets another database as "enclave": one that stays as it is."""

    async def fingerprint() -> dict[str, str]:
        return {"owner": "the same"}

    monkeypatch.setattr(looking, "fingerprint_of_enclave", fingerprint)
    yield
    asyncio.run(database.rebuild())


@pytest.fixture
def window(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> SecondWindow:
    window = SecondWindow(capsys)
    monkeypatch.setattr(audit, "Hands", lambda: window)
    return window


def test_feature_4_works_again_and_again(window: SecondWindow, capsys: pytest.CaptureFixture[str]) -> None:
    for _ in range(2):
        window.said, window.results = "", []
        code = try_it.main(["4"])
        said = window.said + capsys.readouterr().out
        assert code == 0, said
        assert "WRONG" not in said and said.count(" ok ") >= 17
        assert "chain verified" in said and '"event"' not in said
        # Look, try to change it, switch the guard off, change it
        assert window.results == ["done", "refused", "done", "done"]
        assert "only a test password" not in said


def test_the_commands_work_in_powershell(window: SecondWindow) -> None:
    try_it.main(["4"])
    lines = window.said[window.said.index("second PowerShell window") :].splitlines()
    shown = [line.strip() for line in lines if line.strip().startswith(("cd ", "docker "))]
    assert shown[0] == r"cd C:\Enclave" and len(shown) == 5
    for command in shown[1:]:
        # PowerShell loses double quotes inside, and reads these three signs as its own
        assert command.count('"') == 2 and not set(command) & set("$`\\")


def test_it_names_the_number_that_the_owner_took(
    window: SecondWindow, capsys: pytest.CaptureFixture[str]
) -> None:
    window.changes = [
        "ALTER TABLE audit_event DISABLE TRIGGER USER",
        "DELETE FROM audit_event WHERE seq = 2",
    ]
    assert try_it.main(["4"]) == 0
    said = window.said + capsys.readouterr().out
    # After the first Enter, nothing is changed yet
    assert said.count("still as it was") == 1
    assert "ok   You changed number 2, and the check names number 2" in said


def test_a_long_break_of_the_owner_is_explained(
    window: SecondWindow, capsys: pytest.CaptureFixture[str]
) -> None:
    window.changes = [
        "ALTER TABLE audit_event DISABLE TRIGGER USER;"
        "UPDATE audit_event SET result = 'x' WHERE seq = 2;"
        "UPDATE session SET last_active_at = now() - interval '31 minutes'"
    ]
    assert try_it.main(["4"]) == 1
    assert "signed out. Please start once more" in capsys.readouterr().out


def test_a_check_that_always_says_fine_is_shown(
    window: SecondWindow, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def blind(sessions: object) -> real_audit.Checked:
        return real_audit.Checked(7, None)

    monkeypatch.setattr(real_audit, "check_log", blind)
    assert try_it.main(["4"]) == 1
    said = window.said + capsys.readouterr().out
    assert said.count("WRONG") == 3 and "Traceback" not in said


def test_without_a_keyboard_only_the_last_step_is_left_out(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    class NoKeyboard(audit.Hands):
        def press_enter(self, words: str) -> None:
            raise EOFError

    monkeypatch.setattr(audit, "Hands", NoKeyboard)
    assert try_it.main(["4"]) == 0
    said = capsys.readouterr().out
    assert "I have no keyboard here, so I leave this step out" in said and "WRONG" not in said


def test_a_change_in_enclave_is_noticed(
    window: SecondWindow, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    values = iter(["before", "after"])

    async def fingerprint() -> dict[str, str]:
        return {"owner": next(values)}

    monkeypatch.setattr(looking, "fingerprint_of_enclave", fingerprint)
    assert try_it.main(["4"]) == 1
    assert capsys.readouterr().out.count("WRONG") == 1
