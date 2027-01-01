import asyncio
from collections.abc import Iterator

import database
import pytest
import try_it
from fakes.phone import Clock, Phone
from sqlalchemy import text
from tries import looking, sign_in
from tries.looking import fingerprint_of_enclave

from enclave.auth import sign_in as real_sign_in
from enclave.db import make_engine


class FakeHands(sign_in.Hands):
    """An owner who never makes a mistake, with a phone that never makes them wait."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._passwords = iter(["only a test password", "another test password"])
        self.phone: Phone | None = None

    def type_password(self, words: str) -> str:
        return next(self._passwords)

    def scan(self, address: str, key: str) -> None:
        super().scan(address, key)
        assert key in address
        self.phone = Phone(key, self._clock)

    def type_code(self, words: str) -> str:
        assert self.phone
        return self.phone.next_code()


@pytest.fixture(autouse=True)
def only_the_test_database(_migrated: None, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Here the script gets another database as "enclave": one that stays as it is."""

    async def fingerprint() -> dict[str, str]:
        return {"owner": "the same"}

    monkeypatch.setattr(looking, "fingerprint_of_enclave", fingerprint)
    yield
    asyncio.run(database.rebuild())


def use(hands: sign_in.Hands, clock: Clock, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sign_in, "Hands", lambda: hands)
    monkeypatch.setattr(sign_in, "CLOCK", clock)


def test_feature_3_works_again_and_again(
    clock: Clock, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    for _ in range(2):
        use(FakeHands(clock), clock, monkeypatch)
        code = try_it.main(["3"])
        said = capsys.readouterr().out
        assert code == 0, said
        assert "WRONG" not in said and said.count(" ok ") >= 20
        # The passwords are only typed, never shown, and no log is between the lines
        assert "only a test password" not in said and "another test password" not in said
        assert '"event"' not in said


def test_a_mistake_of_the_server_is_shown(
    clock: Clock, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    use(FakeHands(clock), clock, monkeypatch)
    monkeypatch.setattr(real_sign_in, "WRONG_CODES_UNTIL_THE_TRIPWIRE", 4)
    assert try_it.main(["3"]) == 1
    said = capsys.readouterr().out
    assert "WRONG Your browser is signed out. [200]" in said
    assert "WRONG You are in, but only for one thing. [200 done]" in said
    assert "came out wrong" in said and "Traceback" not in said


def test_typing_mistakes_of_the_owner_are_no_problem(
    clock: Clock, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    class Clumsy(FakeHands):
        """Types everything wrong at first: a short password, a wrong code, a used code, letters."""

        def __init__(self, clock: Clock) -> None:
            super().__init__(clock)
            self._passwords = iter(
                ["short", "only a test password", "only a test password", "tiny", "another test password"]
            )
            self._codes = self._many_codes()

        def type_code(self, words: str) -> str:
            return next(self._codes)

        def _many_codes(self) -> Iterator[str]:
            assert self.phone
            yield self.phone.wrong_code()
            yield "abc"
            good = self.phone.next_code()
            yield good
            while True:
                yield good  # The app still shows the old one
                yield self.phone.wrong_code()
                good = self.phone.next_code()
                yield good

    use(Clumsy(clock), clock, monkeypatch)
    code = try_it.main(["3"])
    said = capsys.readouterr().out
    assert code == 0, said


def test_a_change_in_enclave_is_noticed(
    clock: Clock, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    values = iter(["before", "after"])

    async def fingerprint() -> dict[str, str]:
        return {"owner": next(values)}

    use(FakeHands(clock), clock, monkeypatch)
    monkeypatch.setattr(looking, "fingerprint_of_enclave", fingerprint)
    assert try_it.main(["3"]) == 1
    assert capsys.readouterr().out.count("WRONG") == 1


def test_without_a_keyboard_it_says_what_to_do(
    clock: Clock, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    class NoKeyboard(FakeHands):
        def type_password(self, words: str) -> str:
            raise EOFError

    use(NoKeyboard(clock), clock, monkeypatch)
    assert try_it.main(["3"]) == 1
    assert "keyboard" in capsys.readouterr().out


def test_ctrl_c_ends_it_without_a_wall_of_text(
    clock: Clock, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    class Impatient(FakeHands):
        def type_code(self, words: str) -> str:
            raise KeyboardInterrupt

    use(Impatient(clock), clock, monkeypatch)
    assert try_it.main(["3"]) == 1
    assert "Stopped" in capsys.readouterr().out


async def test_the_fingerprint_changes_with_every_row(tables: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(looking, "address_of_enclave", database.address)
    before = await fingerprint_of_enclave()
    assert before.keys() >= {"owner", "session", "recovery_code", "login_attempt"}
    assert await fingerprint_of_enclave() == before
    engine = make_engine(database.address("db_app_url"))
    async with engine.begin() as connection:
        await connection.execute(text("INSERT INTO login_attempt (method, result) VALUES ('a', 'b')"))
        # The owner's own worker does this every minute, also while somebody tries a feature
        await connection.execute(text("INSERT INTO timed_job (name) VALUES ('look_for_left_jobs')"))
    await engine.dispose()
    after = await fingerprint_of_enclave()
    assert [table for table in before if before[table] != after[table]] == ["login_attempt"]
