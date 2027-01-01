import asyncio
import sys

import database
import pytest
import try_it
from fakes.terminal import Terminal
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from enclave.db import make_engine
from enclave.owner import Owner


@pytest.fixture(autouse=True)
def only_the_test_database(_migrated: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """Here even the steps that look at the database "enclave" get the test database."""

    async def a_real_owner() -> int:
        return 1

    monkeypatch.setattr(try_it, "owners_in_enclave", a_real_owner)
    monkeypatch.setattr(try_it, "address_of_enclave", database.address)
    monkeypatch.setattr(try_it, "ask_the_server", lambda: "ok")


def owners(*, add_one: bool = False) -> int:
    async def count() -> int:
        engine = make_engine(database.address("db_app_url"))
        async with AsyncSession(engine) as session, session.begin():
            if add_one:
                session.add(Owner(email="anna@example.com", password_hash="$argon2id$from-another-test"))
                await session.flush()
            found = await session.scalar(select(func.count()).select_from(Owner))
        await engine.dispose()
        return found or 0

    return asyncio.run(count())


def test_feature_2_works_again_and_again_and_leaves_nothing_behind(
    capsys: pytest.CaptureFixture[str],
) -> None:
    asyncio.run(database.rebuild())
    assert owners(add_one=True) == 1
    for _ in range(2):
        assert try_it.main(["2"]) == 0
        said = capsys.readouterr().out
        assert "WRONG" not in said and said.count(" ok ") >= 8
        assert owners() == 0


def test_a_wrong_step_is_shown_and_counts(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(try_it, "ask_the_server", lambda: "not ok")
    assert try_it.main(["2"]) == 1
    said = capsys.readouterr().out
    assert said.count("WRONG") == 1 and "1 thing came out wrong" in said


def test_a_step_that_breaks_does_not_hide_the_others(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def nobody_there() -> str:
        raise OSError("no answer")

    monkeypatch.setattr(try_it, "ask_the_server", nobody_there)
    assert try_it.main(["2"]) == 1
    said = capsys.readouterr().out
    assert "no answer" in said and "Traceback" not in said and said.count(" ok ") >= 7


@pytest.mark.parametrize("arguments", [[], ["99"], ["two"], ["2", "3"]])
def test_an_unknown_number_shows_what_there_is(
    arguments: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert try_it.main(arguments) == 1
    assert "python tests/try_it.py 2" in capsys.readouterr().out


@pytest.mark.parametrize("question", ["the password", "the code"])
def test_one_ctrl_c_is_enough(question: str) -> None:
    with Terminal(sys.executable, try_it.__file__, "3") as window:
        window.wait_for("(you don't see it)")
        assert not window.shows_typed_letters()
        if question == "the code":
            window.type("only a test password")
            window.wait_for("your app shows now")
        window.press_ctrl_c()
        assert window.exit_code(seconds=3) == 1
        assert "Stopped." in window.said and "Traceback" not in window.said
        assert window.shows_typed_letters()
