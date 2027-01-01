"""When a timed job is planned, and if it is due now. No database, no worker, and no waiting."""

from calendar import SUNDAY
from datetime import UTC, datetime, time, timedelta, tzinfo
from zoneinfo import ZoneInfo

import pytest

from enclave.worker.plans import Daily, Every, Plan, Weekly, is_due

COLOMBO = ZoneInfo("Asia/Colombo")
# It has summer time: in one night there is no 02:30, and in another one it comes twice
BERLIN = ZoneInfo("Europe/Berlin")

at = datetime.fromisoformat

NIGHTLY = Daily(time(3), COLOMBO)
# 3 January 2027 is a Sunday
SUNDAYS = Weekly(SUNDAY, time(3), COLOMBO)


# The newest planned time


@pytest.mark.parametrize(
    ("plan", "now", "latest"),
    [
        (Every(5), "2027-01-01T10:04:59.999999Z", "2027-01-01T10:00:00Z"),
        (Every(5), "2027-01-01T10:05:00Z", "2027-01-01T10:05:00Z"),
        (Every(5), "2027-01-01T10:05:00.000001Z", "2027-01-01T10:05:00Z"),
        (NIGHTLY, "2027-01-02T02:59:59.999999+05:30", "2027-01-01T03:00:00+05:30"),
        (NIGHTLY, "2027-01-02T03:00:00+05:30", "2027-01-02T03:00:00+05:30"),
        (NIGHTLY, "2027-01-02T03:00:00.000001+05:30", "2027-01-02T03:00:00+05:30"),
        (SUNDAYS, "2027-01-03T02:59:59.999999+05:30", "2026-12-27T03:00:00+05:30"),
        (SUNDAYS, "2027-01-03T03:00:00+05:30", "2027-01-03T03:00:00+05:30"),
        (SUNDAYS, "2027-01-03T03:00:00.000001+05:30", "2027-01-03T03:00:00+05:30"),
        (SUNDAYS, "2027-01-09T23:59:59+05:30", "2027-01-03T03:00:00+05:30"),
    ],
)
def test_the_newest_planned_time_that_is_not_later_than_now(plan: Plan, now: str, latest: str) -> None:
    # It does not matter in which zone somebody says what time it is. In UTC, 03:00 is still the day before
    for zone in (UTC, COLOMBO, BERLIN):
        assert plan.latest(at(now).astimezone(zone)) == at(latest)


@pytest.mark.parametrize("zone", [UTC, BERLIN], ids=str)
@pytest.mark.parametrize(
    ("now", "latest"),
    [
        # 28 March: one second after 01:59:59 it is 03:00:00. So this time it is an hour later
        ("2027-03-28T03:29:59+02:00", "2027-03-27T02:30:00+01:00"),
        ("2027-03-28T03:30:00+02:00", "2027-03-28T03:30:00+02:00"),
        ("2027-03-29T02:29:59+02:00", "2027-03-28T03:30:00+02:00"),
        ("2027-03-29T02:30:00+02:00", "2027-03-29T02:30:00+02:00"),
        # 31 October: one second after 02:59:59 it is 02:00:00 again. Only the first 02:30 counts
        ("2027-10-31T02:29:59+02:00", "2027-10-30T02:30:00+02:00"),
        ("2027-10-31T02:30:00+02:00", "2027-10-31T02:30:00+02:00"),
        ("2027-10-31T02:29:59+01:00", "2027-10-31T02:30:00+02:00"),
        ("2027-10-31T02:30:00+01:00", "2027-10-31T02:30:00+02:00"),
        ("2027-11-01T02:29:59+01:00", "2027-10-31T02:30:00+02:00"),
        ("2027-11-01T02:30:00+01:00", "2027-11-01T02:30:00+01:00"),
    ],
)
def test_once_a_night_also_when_summer_time_begins_or_ends(now: str, latest: str, zone: tzinfo) -> None:
    assert Daily(time(2, 30), BERLIN).latest(at(now).astimezone(zone)) == at(latest)


def test_a_week_in_which_summer_time_begins() -> None:
    noon = Weekly(SUNDAY, time(12), BERLIN)
    assert noon.latest(at("2027-03-28T11:59:59+02:00")) == at("2027-03-21T12:00:00+01:00")
    assert noon.latest(at("2027-03-28T12:00:00+02:00")) == at("2027-03-28T12:00:00+02:00")


# Is it due?


# It was planned for this Sunday at 03:00, and that was two hours ago
PLANNED = at("2027-01-03T03:00:00+05:30")
NOW = PLANNED + timedelta(hours=2)


@pytest.mark.parametrize(
    ("last_run", "due"),
    [
        pytest.param(None, True, id="it never ran"),
        pytest.param(PLANNED - timedelta(days=7), True, id="last Sunday"),
        pytest.param(PLANNED - timedelta(seconds=1), True, id="it began just before, and ended after it"),
        pytest.param(PLANNED, False, id="exactly then"),
        pytest.param(PLANNED + timedelta(seconds=1), False, id="just after it"),
        pytest.param(NOW, False, id="right now"),
        # The clock of the PC was wrong. Otherwise this job would wait for a year
        pytest.param(NOW + timedelta(days=365), True, id="next year"),
    ],
)
def test_a_job_is_due_when_it_did_not_run_since_it_was_planned(last_run: datetime | None, due: bool) -> None:
    assert is_due(SUNDAYS, last_run, NOW) is due


def test_what_was_missed_for_two_weeks_runs_once() -> None:
    """Not once for each missed time."""
    assert is_due(SUNDAYS, PLANNED - timedelta(days=14), NOW)
    just_ran = NOW
    assert not is_due(SUNDAYS, just_ran, NOW + timedelta(minutes=1))
    assert not is_due(SUNDAYS, just_ran, PLANNED + timedelta(days=7, seconds=-1))
    assert is_due(SUNDAYS, just_ran, PLANNED + timedelta(days=7))


def test_a_job_for_each_minute() -> None:
    ran = at("2027-01-01T10:05:40Z")
    assert not is_due(Every(1), ran, at("2027-01-01T10:05:59Z"))
    assert is_due(Every(1), ran, at("2027-01-01T10:06:00Z"))
