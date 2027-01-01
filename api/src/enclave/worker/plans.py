"""When a timed job is planned, and if it is due now. It knows no database and has no clock of its own."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo


class Plan(Protocol):
    """When a job should run."""

    def latest(self, now: datetime) -> datetime:
        """The newest planned time that is not later than now."""


def is_due(plan: Plan, last_run: datetime | None, now: datetime) -> bool:
    """Should this job run now?

    `last_run` is when its last run began, of all runs that were finished. None: it never ran.
    """
    if last_run is None:
        return True
    if last_run > now:
        return True
    return last_run < plan.latest(now)


_START = datetime(1970, 1, 1, tzinfo=UTC)


@dataclass(frozen=True)
class Every:
    """Every few minutes, for example at 10:00, 10:05, 10:10."""

    minutes: int

    def latest(self, now: datetime) -> datetime:
        now = now.astimezone(UTC)
        return now - (now - _START) % timedelta(minutes=self.minutes)


@dataclass(frozen=True)
class Daily:
    at: time
    zone: ZoneInfo

    def latest(self, now: datetime) -> datetime:
        today = now.astimezone(self.zone).date()
        planned = _moment(today, self.at, self.zone)
        return planned if planned <= now else _moment(today - timedelta(days=1), self.at, self.zone)


@dataclass(frozen=True)
class Weekly:
    # Monday is 0, like in Python's `calendar`
    day: int
    at: time
    zone: ZoneInfo

    def latest(self, now: datetime) -> datetime:
        today = now.astimezone(self.zone).date()
        # Today, or the last time that it was this day of the week
        day = today - timedelta(days=(today.weekday() - self.day) % 7)
        planned = _moment(day, self.at, self.zone)
        return planned if planned <= now else _moment(day - timedelta(days=7), self.at, self.zone)


def _moment(day: date, at: time, zone: ZoneInfo) -> datetime:
    """In UTC. Python compares two times of the same zone without a look at summer time."""
    return datetime.combine(day, at, zone).astimezone(UTC)
