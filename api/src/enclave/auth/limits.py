"""The rules of D39 about tries, as plain functions. They know no database and no web, so a test can go
through two days in a millisecond."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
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
# The first joint entry comes at once, and then at most one in so much time
JOINT_PAUSE = timedelta(hours=1)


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
    return standing if _still_counts(standing.last_try_at, now) else Standing()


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


# What the log gets


@dataclass(frozen=True)
class Logged:
    """What the log has said about one address. The names are those of the columns in `logged_ip`."""

    # Its last entry of its own. For 24 hours after that, it has one of the places
    own_entry_at: datetime | None = None
    # Its last entry about a try while it was blocked
    blocked_entry_at: datetime | None = None
    # The joint entry after which it was counted last, for the next one. So it counts once in each
    joint_at: datetime | None = None


@dataclass(frozen=True)
class Untold:
    """What the next joint entry has to say. The names are those of the columns in `joint_entry`."""

    # When the last one came
    told_at: datetime | None = None
    # Since then
    addresses: int = 0
    tries: int = 0


@dataclass(frozen=True)
class Share:
    """What the log gets from one try, and how everything stands after it. At most one entry."""

    logged: Logged
    untold: Untold
    # About this try alone
    own_entry: bool = False
    # About all addresses without a place, with these numbers
    joint_entry: Untold | None = None
    # `login_attempt` counts this try for its address. False: for all addresses without a place together
    by_itself: bool = True


def share_of_the_log(
    logged: Logged,
    own_entries: Iterable[datetime | None],
    untold: Untold,
    now: datetime,
    *,
    always: bool,
    blocked: bool,
) -> Share:
    """Does this try get an entry of its own, does the joint one count it, or does the log hear nothing?

    `own_entries`: the last entry of its own of every address. `always`: this try gets one, whatever
    happens. It needs no place and takes none. `blocked`: nobody has looked at this try.
    """
    if always:
        return Share(logged, untold, own_entry=True)
    places_taken = sum(_still_counts(at, now) for at in own_entries)
    if _still_counts(logged.own_entry_at, now) or places_taken < PLACES:
        if not blocked:
            return Share(replace(logged, own_entry_at=now), untold, own_entry=True)
        if _still_counts(logged.blocked_entry_at, now):
            return Share(logged, untold)
        return Share(replace(logged, own_entry_at=now, blocked_entry_at=now), untold, own_entry=True)

    is_new = logged.joint_at is None or logged.joint_at != untold.told_at
    logged = replace(logged, joint_at=untold.told_at)
    untold = replace(untold, addresses=untold.addresses + is_new, tries=untold.tries + 1)
    if joint_entry_is_due(untold, now):
        return Share(logged, Untold(told_at=now), joint_entry=untold, by_itself=False)
    return Share(logged, untold, by_itself=False)


def joint_entry_is_due(untold: Untold, now: datetime) -> bool:
    return untold.tries > 0 and not _is_younger(untold.told_at, JOINT_PAUSE, now)


# How old is a time?


def _still_counts(at: datetime | None, now: datetime) -> bool:
    return _is_younger(at, FORGOTTEN_AFTER, now)


def _is_younger(at: datetime | None, age: timedelta, now: datetime) -> bool:
    """A time that lies ahead is not: it was written while the clock of the PC was wrong."""
    return at is not None and is_ahead(at + age, age, now)
