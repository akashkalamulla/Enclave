"""The rules of D39 about tries, as plain functions. They know no database and no web, so a test can go
through two days in a millisecond."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import ceil

from enclave.waits import is_ahead

# So many wrong tries, and the address is locked
TRIES = 5
# The first lock, the second one in a row, and every one after that
LOCKS = (timedelta(minutes=15), timedelta(hours=1), timedelta(hours=24))
# With the right password, from all addresses together. Then codes from the app are refused
MOST_WRONG_CODES = 10
# An address that was quiet for so long begins at zero. And for so long, a wrong code counts
FORGOTTEN_AFTER = timedelta(hours=24)
# So many addresses in 24 hours have entries of their own in the log. All others share one
PLACES = 20


# One address


@dataclass(frozen=True)
class Standing:
    """How an address stands. The names are those of the columns in `ip_lockout`."""

    # Wrong ones since the last lock
    tries: int = 0
    # So many in a row
    locks: int = 0
    last_try_at: datetime | None = None
    locked_until: datetime | None = None


@dataclass(frozen=True)
class TriesLeft:
    """What the page may show. It depends only on the address, never on what was wrong.

    `lock_seconds` is how long the next lock lasts. Without a try left: how long this one still lasts.
    """

    tries_left: int
    lock_seconds: int


def is_locked(standing: Standing, now: datetime) -> bool:
    return _rest_of_lock(standing, now) > timedelta(0)


def one_more(standing: Standing, now: datetime) -> Standing:
    """How the address stands with this try. It counts as a wrong one until somebody knows better.

    The last try that it has locks it at once. And while it is locked, nothing counts.
    """
    if is_locked(standing, now):
        return standing
    before = _unless_forgotten(standing, now)
    if before.tries + 1 < TRIES:
        return Standing(before.tries + 1, before.locks, last_try_at=now)
    return Standing(0, before.locks + 1, last_try_at=now, locked_until=now + next_lock(before.locks))


def numbers_for_the_page(standing: Standing, now: datetime) -> TriesLeft:
    if is_locked(standing, now):
        # Rounded up: as long as it is locked, the page must not say 0
        return TriesLeft(0, ceil(_rest_of_lock(standing, now).total_seconds()))
    standing = _unless_forgotten(standing, now)
    return TriesLeft(TRIES - standing.tries, int(next_lock(standing.locks).total_seconds()))


def next_lock(locks_before: int) -> timedelta:
    """How long the next lock of an address lasts. `locks_before`: so often it was locked already."""
    if locks_before == 0:
        return LOCKS[0]
    if locks_before == 1:
        return LOCKS[1]
    return LOCKS[2]


def _rest_of_lock(standing: Standing, now: datetime) -> timedelta:
    until = _unless_forgotten(standing, now).locked_until
    return until - now if until else timedelta(0)


def _unless_forgotten(standing: Standing, now: datetime) -> Standing:
    """The same one, or a new beginning."""
    return standing if standing.last_try_at and _still_counts(standing.last_try_at, now) else Standing()


# The whole account


def codes_closed_until(times: Sequence[datetime], now: datetime) -> datetime | None:
    """Until when codes from the app are refused, also the right ones. None: they are not.

    `times`: when a wrong code came with the right password.
    """
    counting = [at for at in times if _still_counts(at, now)]
    return min(counting) + FORGOTTEN_AFTER if len(counting) >= MOST_WRONG_CODES else None


def one_more_wrong_code(times: Sequence[datetime], now: datetime) -> list[datetime]:
    """The times that still count, with this one. But while codes are refused, nothing makes that longer."""
    counting = [at for at in times if _still_counts(at, now)]
    return counting if len(counting) >= MOST_WRONG_CODES else [*counting, now]


def _still_counts(at: datetime, now: datetime) -> bool:
    """A time that lies ahead does not: it was written while the clock of the PC was wrong."""
    return is_ahead(at + FORGOTTEN_AFTER, FORGOTTEN_AFTER, now)
