from datetime import UTC, datetime, timedelta

import pytest

from enclave.waits import is_ahead, wait_after

NOW = datetime(2027, 1, 1, 12, tzinfo=UTC)
QUARTER = timedelta(minutes=15)


@pytest.mark.parametrize(("tries", "minutes"), [(1, 1), (2, 2), (3, 5), (4, 5), (1000, 5)])
def test_the_waits_get_longer_and_then_stay_at_the_last_one(tries: int, minutes: int) -> None:
    waits = [timedelta(minutes=number) for number in (1, 2, 5)]
    assert wait_after(tries, waits) == timedelta(minutes=minutes)


@pytest.mark.parametrize(
    ("seconds", "ahead"),
    [
        (-1, False),
        # Exactly now: the wait is over
        (0, False),
        (1, True),
        (15 * 60, True),
        # The clock was set back a little after somebody has written this down
        (16 * 60, True),
        # Nobody waits so long. So this was written while the clock was wrong
        (16 * 60 + 1, False),
        (365 * 24 * 3600, False),
    ],
)
def test_only_a_time_that_can_be_true_is_ahead(seconds: int, ahead: bool) -> None:
    assert is_ahead(NOW + timedelta(seconds=seconds), QUARTER, NOW) is ahead
