"""How long to wait before the next try, and which times in the database nobody should believe."""

from collections.abc import Sequence
from datetime import datetime, timedelta

# The clock of a PC goes a little back when it compares itself with the internet
CLOCK_STEP = timedelta(minutes=1)


def wait_after(tries: int, waits: Sequence[timedelta]) -> timedelta:
    """The wait after this many tries. When the list is over, its last one counts for every try."""
    return waits[:tries][-1]


def is_ahead(until: datetime, longest: timedelta, now: datetime) -> bool:
    """Is this time still to come? `longest` is the longest wait that anybody writes down here.

    A time further away was written while the clock of the PC was wrong. It counts as over,
    because otherwise an alert or a job could be held back for a year.
    """
    return now < until <= now + longest + CLOCK_STEP
