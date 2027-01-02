"""Which emails may go out now (D38). It knows no database and no mail server."""

from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from enclave.alerts.letters import Collected, Told, collected_as
from enclave.events import Kind
from enclave.waits import is_ahead

# After the first try, the second, and so on
WAITS = [timedelta(minutes=minutes) for minutes in (1, 2, 5, 10, 15)]
# Between two emails about the same group of tries
PAUSE = timedelta(minutes=15)
# These go out before everything else
FIRST: dict[str, int] = {Kind.TRIPWIRE_FIRED: 1, Kind.APP_CODES_CLOSED: 2}


@dataclass(frozen=True)
class Waiting:
    """An alert that is not delivered yet."""

    told: Told
    attempts: int
    next_try_at: datetime | None


@dataclass(frozen=True)
class Due:
    """An email that may go out now."""

    # The oldest first
    told: tuple[Told, ...]
    # So often it was tried already
    attempts: int
    # From this moment on, it was allowed to go out
    since: datetime


def due_letters(
    waiting: Sequence[Waiting], delivered: Mapping[Collected, Collection[datetime]], now: datetime
) -> list[Due]:
    """Which emails may go out now, the most important one first.

    Of each group, `waiting` has the oldest first. `delivered` has the times of the last emails about each
    group of tries.

    Tries of the same group share one email. They wait until the last one is 15 minutes old,
    and as long as another one of them is on its way: each sending is written down before it begins.
    """
    due, groups = [], defaultdict[Collected, list[Waiting]](list)
    for one in waiting:
        if group := collected_as(one.told):
            groups[group].append(one)
        elif not _tried_just_now(one, now):
            due.append(_letter([one], since=one.told.at))
    for group, members in groups.items():
        pauses = [at + PAUSE for at in delivered.get(group, ())]
        tried = any(_tried_just_now(one, now) for one in members)
        too_soon = any(is_ahead(end, PAUSE, now) for end in pauses)
        if not (tried or too_soon):
            over = [end for end in pauses if end <= now]
            due.append(_letter(members, since=max([members[0].told.at, *over])))
    return sorted(due, key=lambda one: (FIRST.get(one.told[0].kind, 3), one.told[0].seq))


def _tried_just_now(one: Waiting, now: datetime) -> bool:
    return one.next_try_at is not None and is_ahead(one.next_try_at, WAITS[-1], now)


def _letter(group: Sequence[Waiting], *, since: datetime) -> Due:
    return Due(tuple(one.told for one in group), max(one.attempts for one in group), since)
