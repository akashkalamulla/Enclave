"""The log. It has a guest list: only what is on the list is written, so no name slips in by mistake."""

import logging
import re

import structlog
from structlog.typing import EventDict, Processor, WrappedLogger

from enclave.config import Settings

SAFE_FIELDS = frozenset(
    {
        "event",
        "level",
        "time",
        "version",
        "request",
        "method",
        "route",
        "status",
        "ms",
        "ref",
        "kind",
        "place",
        "line",
        "hidden",
    }
)

# An own event is a fixed name like "piece_stored", never a sentence with something typed into it
_EVENT = re.compile(r"[a-z][a-z0-9_]*")


class _FixedText(str):
    """Text that is written in the code of the web server, without the values that belong into it."""


def configure_logging(settings: Settings) -> None:
    """Send every message, also those of other libraries, through the guest list."""
    dev = settings.enclave_env == "dev"
    last: Processor = (
        structlog.dev.ConsoleRenderer(
            timestamp_key="time", exception_formatter=structlog.dev.plain_traceback, sort_keys=False
        )
        if dev
        else structlog.processors.JSONRenderer()
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True, key="time"),
            _GuestList(version=settings.enclave_version, show_errors=dev),
            last,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        # So a test can look at what is written
        cache_logger_on_first_use=False,
    )

    logging.basicConfig(handlers=[_FromLibraries()], level=logging.WARNING, force=True)
    # uvicorn has set up its own log before it builds the server
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        library = logging.getLogger(name)
        library.handlers.clear()
        # Its line for each request would hold the real address. We write our own line instead
        library.propagate = name != "uvicorn.access"
    logging.getLogger("uvicorn.error").setLevel(logging.INFO)
    # The text of a Python warning can hold a value
    logging.captureWarnings(True)


class _GuestList:
    """Drops every field that is not on the list, and says only the names of what it dropped."""

    def __init__(self, *, version: str, show_errors: bool) -> None:
        self._version = version
        self._show_errors = show_errors

    def __call__(self, logger: WrappedLogger, method: str, fields: EventDict) -> EventDict:
        error = fields.pop("exc_info", None)
        safe: EventDict = {name: value for name, value in fields.items() if name in SAFE_FIELDS}
        event = safe.get("event")
        if not isinstance(event, _FixedText) and not (isinstance(event, str) and _EVENT.fullmatch(event)):
            safe["event"] = "hidden_text"
        if hidden := sorted(fields.keys() - SAFE_FIELDS):
            safe["hidden"] = hidden
        safe["version"] = self._version
        if error and self._show_errors:
            safe["exc_info"] = error
        return safe


class _FromLibraries(logging.Handler):
    """Hands the messages of other libraries to our log. Their text stays out, it could hold anything."""

    def emit(self, record: logging.LogRecord) -> None:
        event = "library_message"
        if record.name == "uvicorn.error" and isinstance(record.msg, str):
            # Without its values: one of them is the whole address of a WebSocket.
            # More than one line is a traceback, and that can hold anything too.
            text = record.msg.strip()
            if "\n" not in text:
                event = _FixedText(text)
        # Some libraries have levels of their own, like 35. structlog knows only 10, 20, 30, 40 and 50
        level = min(record.levelno // 10 * 10, logging.CRITICAL)
        structlog.get_logger().log(level, event, place=record.name, exc_info=record.exc_info)
