import json
import logging
import warnings
from collections.abc import Callable

import pytest
import structlog
from helpers import SETTINGS, get

from enclave.config import Settings
from enclave.logs import configure_logging
from enclave.main import create_app


def test_only_fields_on_the_list_are_written(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(SETTINGS)
    structlog.get_logger().info("piece_stored", status=200, filename="holiday.jpg", email="anna@example.com")
    line = json.loads(capsys.readouterr().out)
    assert (line["status"], line["version"], line["hidden"]) == (200, "0.1.0", ["email", "filename"])
    assert line["time"].endswith("Z") and "holiday" not in str(line) and "anna" not in str(line)


@pytest.mark.parametrize(
    ("write", "event"),
    [
        (lambda: structlog.get_logger().info("could not open holiday.jpg"), "hidden_text"),
        (lambda: logging.getLogger("some.library").warning("could not open holiday.jpg"), "library_message"),
        (lambda: warnings.warn("could not open holiday.jpg", stacklevel=1), "library_message"),
        # uvicorn writes the whole address of a WebSocket, and a whole traceback when the start fails
        (
            lambda: logging.getLogger("uvicorn.error").info(
                '%s - "WebSocket %s" [accepted]', "192.0.2.1", "/api/v1/ws?name=holiday.jpg"
            ),
            '%s - "WebSocket %s" [accepted]',
        ),
        (
            lambda: logging.getLogger("uvicorn.error").error(
                "Traceback:\n  holiday.jpg\nOSError: holiday.jpg"
            ),
            "library_message",
        ),
    ],
)
def test_free_text_is_never_written(
    write: Callable[[], None], event: str, capsys: pytest.CaptureFixture[str]
) -> None:
    configure_logging(SETTINGS)
    write()
    captured = capsys.readouterr()
    assert captured.err == ""
    assert len(captured.out.splitlines()) == 1 and "holiday" not in captured.out
    assert json.loads(captured.out)["event"] == event


def test_messages_of_the_web_server_go_through_the_same_pipe(capsys: pytest.CaptureFixture[str]) -> None:
    # uvicorn sets up its own log before it builds the server
    own = logging.getLogger("uvicorn")
    own.addHandler(logging.StreamHandler())
    own.propagate = False
    configure_logging(SETTINGS)
    logging.getLogger("uvicorn.error").info("Application startup complete.")
    captured = capsys.readouterr()
    line = json.loads(captured.out)
    assert (line["event"], line["version"], captured.err) == ("Application startup complete.", "0.1.0", "")


@pytest.mark.parametrize(("env", "shown"), [("dev", True), ("prod", False)])
def test_only_dev_shows_the_whole_error(env: str, shown: bool, capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(Settings.model_validate({"enclave_env": env, "enclave_version": "0.1.0"}))
    try:
        raise ValueError("test text")
    except ValueError:
        structlog.get_logger().exception("request_failed")
    out = capsys.readouterr().out
    assert ("Traceback" in out, "test text" in out) == (shown, shown)
    assert "request_failed" in out


async def test_a_good_health_check_is_quiet(capsys: pytest.CaptureFixture[str]) -> None:
    await get(create_app(SETTINGS), "/api/v1/healthz")
    assert capsys.readouterr().out == ""


async def test_a_bad_health_check_is_not_quiet(capsys: pytest.CaptureFixture[str]) -> None:
    async def no() -> bool:
        return False

    await get(create_app(SETTINGS, checks=[no]), "/api/v1/healthz")
    line = json.loads(capsys.readouterr().out)
    assert (line["event"], line["method"], line["status"]) == ("request", "GET", 503)
    assert line["ms"] >= 0


def test_the_web_server_writes_no_second_line_for_a_request(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(SETTINGS)
    access = logging.getLogger("uvicorn.access")
    # uvicorn asks this, and only then writes a line for each request
    assert not access.hasHandlers()
    access.info("GET /holiday.jpg")
    assert "".join(capsys.readouterr()) == ""


def test_a_level_that_only_a_library_knows_does_not_break_anything(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging(SETTINGS)
    logging.getLogger("some.library").log(35, "could not open holiday.jpg")
    line = json.loads(capsys.readouterr().out)
    assert (line["event"], line["level"], line["place"]) == ("library_message", "warning", "some.library")
