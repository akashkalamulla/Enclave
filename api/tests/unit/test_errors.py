import inspect
import json
import re
from collections.abc import Callable

import pytest
from fastapi import HTTPException
from helpers import SETTINGS, get, post
from pydantic import BaseModel, ConfigDict
from starlette.types import Message, Receive, Scope, Send

from enclave import health
from enclave.errors import Busy, error_place, error_ref, log_bug
from enclave.logs import configure_logging
from enclave.main import create_app
from enclave.middleware import AnswerMiddleware


class Size(BaseModel):
    model_config = ConfigDict(extra="forbid")

    size: int


def log_lines(capsys: pytest.CaptureFixture[str]) -> dict[str, dict[str, object]]:
    return {line["event"]: line for line in map(json.loads, capsys.readouterr().out.splitlines())}


async def test_a_bug_shows_a_code_and_never_its_text(capsys: pytest.CaptureFixture[str]) -> None:
    app = create_app(SETTINGS)

    @app.get("/api/v1/boom/{name}")
    async def boom(name: str) -> None:
        raise ValueError(f"could not open {name}")

    answer = await get(app, "/api/v1/boom/holiday.jpg?token=abc123")
    ref = answer.json()["ref"]
    assert (answer.status_code, answer.json()) == (500, {"code": "internal_error", "ref": ref})
    assert re.fullmatch(r"E-[0-9A-HJKMNP-TV-Z]{4}", ref)
    assert (answer.headers["x-enclave-version"], answer.headers["cache-control"]) == ("0.1.0", "no-store")

    log = "".join(capsys.readouterr())
    assert "holiday" not in log and "abc123" not in log
    lines = {line["event"]: line for line in map(json.loads, log.splitlines())}
    bug = lines["request_failed"]
    assert (bug["ref"], bug["kind"], bug["version"]) == (ref, "ValueError", "0.1.0")
    # The place is where the bug is, not the middleware that caught it
    assert bug["place"].startswith("test_errors:") and bug["place"].endswith("boom")
    assert lines["request"]["route"] == "/api/v1/boom/{name}"
    assert lines["request"]["request"] == bug["request"]


async def test_known_errors_have_the_same_shape() -> None:
    app = create_app(SETTINGS)

    @app.post("/api/v1/size")
    async def size(body: Size) -> None: ...

    @app.get("/api/v1/teapot")
    async def teapot() -> None:
        raise HTTPException(418, "no tea for holiday.jpg")

    @app.get("/api/v1/queue")
    async def queue() -> None:
        raise Busy

    missing = await get(app, "/api/v1/nothing")
    assert (missing.status_code, missing.json()) == (404, {"code": "not_found"})
    assert (missing.headers["x-enclave-version"], missing.headers["cache-control"]) == ("0.1.0", "no-store")

    wrong_method = await get(app, "/api/v1/size")
    assert (wrong_method.status_code, wrong_method.json()) == (405, {"code": "method_not_allowed"})
    assert wrong_method.headers["allow"] == "POST"

    other = await get(app, "/api/v1/teapot")
    assert (other.status_code, other.json()) == (418, {"code": "http_error"})

    busy = await get(app, "/api/v1/queue")
    assert (busy.status_code, busy.json()) == (503, {"code": "busy"})
    assert busy.headers["retry-after"] == "2"

    wrong = await post(app, "/api/v1/size", {"size": "holiday.jpg"})
    assert (wrong.status_code, wrong.json()) == (
        422,
        {"code": "validation_failed", "fields": [{"loc": ["body", "size"], "type": "int_parsing"}]},
    )


async def test_the_name_of_an_unknown_field_is_not_repeated() -> None:
    app = create_app(SETTINGS)

    @app.post("/api/v1/size")
    async def size(body: Size) -> None: ...

    wrong = await post(app, "/api/v1/size", {"size": 1, "holiday.jpg": 2})
    assert (wrong.status_code, wrong.json()) == (
        422,
        {"code": "validation_failed", "fields": [{"loc": ["body"], "type": "extra_forbidden"}]},
    )


async def test_a_bug_after_the_answer_has_started_is_raised_again(capsys: pytest.CaptureFixture[str]) -> None:
    async def half_an_answer(scope: Scope, receive: Receive, send: Send) -> None:
        await send({"type": "http.response.start", "status": 200, "headers": []})
        raise OSError("lost holiday.jpg")

    async def receive() -> Message:
        return {"type": "http.request"}

    sent: list[Message] = []

    async def send(message: Message) -> None:
        sent.append(message)

    configure_logging(SETTINGS)
    with pytest.raises(OSError, match="holiday"):
        await AnswerMiddleware(half_an_answer, version="0.1.0")(
            {"type": "http", "method": "GET", "path": "/"}, receive, send
        )
    assert [message["type"] for message in sent] == ["http.response.start"]
    lines = log_lines(capsys)
    assert lines["request_failed"]["kind"] == "OSError"
    assert lines["request"]["status"] == 200


async def test_the_place_is_the_last_function_inside_enclave(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken(results: object) -> str:
        raise ValueError("holiday.jpg")

    monkeypatch.setattr(health, "overall", broken)
    await get(create_app(SETTINGS, checks=[]), "/api/v1/healthz")
    bug = log_lines(capsys)["request_failed"]
    assert bug["place"] == "enclave.health:healthz"
    source, first = inspect.getsourcelines(health.healthz)
    assert bug["line"] in range(first, first + len(source))


def caught(function: Callable[[str], None], text: str) -> Exception:
    try:
        function(text)
    except Exception as error:
        return error
    raise AssertionError("it did not raise")


def open_a(text: str) -> None:
    raise ValueError(text)


def open_b(text: str) -> None:
    raise ValueError(text)


def test_the_same_bug_keeps_its_code() -> None:
    assert error_ref(caught(open_a, "one")) == error_ref(caught(open_a, "two"))
    assert error_ref(caught(open_a, "one")) != error_ref(caught(open_b, "one"))


def test_a_bug_without_a_request_has_a_code_in_the_log_too(capsys: pytest.CaptureFixture[str]) -> None:
    """The worker and the live line have nobody to answer. But the owner finds the code in the log."""
    configure_logging(SETTINGS)
    bug = caught(open_a, "holiday.jpg")
    ref = log_bug("job_broke", bug)
    assert ref == error_ref(bug)
    line = log_lines(capsys)["job_broke"]
    assert (line["ref"], line["kind"], line["level"]) == (ref, "ValueError", "error")
    assert line["place"] == error_place(bug) and isinstance(line["line"], int)
    assert "holiday" not in json.dumps(line)


def test_an_error_that_was_never_raised_has_a_code_too() -> None:
    assert error_place(ValueError("holiday.jpg")) == "unknown"


def test_a_bug_keeps_its_code_when_a_group_carries_it(capsys: pytest.CaptureFixture[str]) -> None:
    """A task group packs every error into a group. Its own place and kind would say nothing."""

    def packed(text: str) -> None:
        raise ExceptionGroup("tasks", [ExceptionGroup("inside", [caught(open_a, text)])])

    configure_logging(SETTINGS)
    bug = caught(open_a, "holiday.jpg")
    assert log_bug("job_broke", caught(packed, "holiday.jpg")) == error_ref(bug)
    line = log_lines(capsys)["job_broke"]
    assert (line["kind"], line["place"]) == ("ValueError", error_place(bug))


def test_a_group_with_two_bugs_is_a_bug_of_its_own() -> None:
    both = ExceptionGroup("tasks", [caught(open_a, "one"), caught(open_b, "one")])
    assert error_ref(both) not in {error_ref(caught(open_a, "one")), error_ref(caught(open_b, "one"))}
