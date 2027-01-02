"""The rules of D39, without a database. So a test goes through two days in a millisecond."""

from datetime import UTC, datetime, timedelta

import pytest

from enclave.auth.limits import (
    Standing,
    codes_closed_until,
    is_locked,
    next_lock,
    numbers_for_the_page,
    one_more,
    one_more_wrong_code,
)

NOON = datetime(2027, 1, 5, 12, tzinfo=UTC)
SECOND, MINUTE, HOUR, DAY = (timedelta(seconds=seconds) for seconds in (1, 60, 3600, 86_400))


# How long is the next lock? The owner writes this one


@pytest.mark.parametrize(
    ("locks_before", "length"),
    [(0, 15 * MINUTE), (1, HOUR), (2, DAY), (3, DAY), (50, DAY)],
)
def test_each_lock_in_a_row_is_longer_and_then_it_stays_at_24_hours(
    locks_before: int, length: timedelta
) -> None:
    assert next_lock(locks_before) == length


# One address


class Address:
    """Somebody who types a wrong password again and again."""

    def __init__(self, standing: Standing = Standing()) -> None:  # noqa: B008, it never changes
        self.standing = standing
        self.now = NOON

    def waits(self, time: timedelta) -> None:
        self.now += time

    def tries(self) -> tuple[int, int]:
        """And hears how it stands."""
        assert not is_locked(self.standing, self.now)
        self.standing = one_more(self.standing, self.now)
        return self.hears()

    def hears(self) -> tuple[int, int]:
        """How many tries are left, and how many seconds the next lock lasts. Locked: how many are left."""
        numbers = numbers_for_the_page(self.standing, self.now)
        return numbers.tries_left, numbers.lock_seconds


def test_one_address_through_two_days() -> None:
    somebody = Address()
    for lock in (15 * MINUTE, HOUR, DAY):
        seconds = int(lock.total_seconds())
        assert somebody.hears() == (5, seconds)
        # The fifth wrong try locks it at once
        assert [somebody.tries() for _ in range(5)] == [(left, seconds) for left in (4, 3, 2, 1, 0)]
        assert is_locked(somebody.standing, somebody.now)
        somebody.waits(lock - SECOND)
        assert is_locked(somebody.standing, somebody.now) and somebody.hears() == (0, 1)
        somebody.waits(SECOND)
        assert not is_locked(somebody.standing, somebody.now)
    # After 24 hours everything is forgotten, and it begins at 15 minutes again
    assert somebody.hears() == (5, 15 * 60)


def test_a_lock_that_still_lasts_never_shows_zero_seconds() -> None:
    somebody = Address()
    for _ in range(5):
        somebody.tries()
    somebody.waits(15 * MINUTE - timedelta(milliseconds=1))
    assert somebody.hears() == (0, 1)


def test_a_request_while_it_is_locked_is_no_wrong_try_and_makes_the_lock_no_longer() -> None:
    somebody = Address()
    for _ in range(5):
        somebody.tries()
    somebody.waits(MINUTE)
    assert one_more(somebody.standing, somebody.now) == somebody.standing


@pytest.mark.parametrize(("pause", "last"), [(DAY - SECOND, (0, 900)), (DAY, (4, 900))])
def test_only_24_hours_without_a_wrong_try_bring_the_count_back_to_zero(
    pause: timedelta, last: tuple[int, int]
) -> None:
    """Otherwise somebody could try four times every 15 minutes, for ever."""
    somebody = Address()
    for _ in range(4):
        somebody.tries()
        somebody.waits(pause)
    assert somebody.tries() == last


def test_24_quiet_hours_also_bring_the_locks_back_to_zero() -> None:
    somebody = Address()
    for _ in range(5):
        somebody.tries()
    somebody.waits(DAY - SECOND)
    assert somebody.hears() == (5, 3600)
    somebody.waits(SECOND)
    assert somebody.hears() == (5, 900)


# The whole account


def test_the_tenth_wrong_code_in_24_hours_closes_the_codes_from_the_app() -> None:
    times: list[datetime] = []
    for hour in range(10):
        now = NOON + hour * HOUR
        assert codes_closed_until(times, now) is None
        times = one_more_wrong_code(times, now)
    # Until the first of the ten is 24 hours old
    end = NOON + DAY
    assert codes_closed_until(times, NOON + 9 * HOUR) == end
    assert codes_closed_until(times, end - SECOND) == end
    assert codes_closed_until(times, end) is None


def test_while_they_are_closed_nothing_makes_it_longer_and_then_one_more_closes_them_again() -> None:
    times = [NOON + hour * HOUR for hour in range(10)]
    end = NOON + DAY
    assert one_more_wrong_code(times, end - SECOND) == times
    times = one_more_wrong_code(times, end)
    assert times == [*(NOON + hour * HOUR for hour in range(1, 10)), end]
    assert codes_closed_until(times, end) == NOON + HOUR + DAY


def test_ten_wrong_codes_in_more_than_24_hours_close_nothing() -> None:
    times: list[datetime] = []
    for number in range(30):
        now = NOON + number * (DAY / 9)
        times = one_more_wrong_code(times, now)
        assert len(times) <= 9 and codes_closed_until(times, now) is None


# The clock of the PC was wrong


# The second one: a PC that took the time of Colombo for world time
@pytest.mark.parametrize("ahead", [365 * DAY, 5.5 * HOUR])
def test_what_happened_in_the_future_counts_as_over(ahead: timedelta) -> None:
    """Otherwise the owner could be locked out for a year, or for hours instead of 15 minutes."""
    wrong = NOON + ahead
    somebody = Address(Standing(tries=0, locks=1, last_try_at=wrong, locked_until=wrong + 15 * MINUTE))
    assert not is_locked(somebody.standing, NOON) and somebody.hears() == (5, 900)
    assert somebody.tries() == (4, 900)
    assert codes_closed_until([wrong] * 10, NOON) is None
    assert one_more_wrong_code([wrong] * 10, NOON) == [NOON]


def test_a_clock_that_goes_back_a_little_forgets_nothing() -> None:
    somebody = Address(Standing(tries=4, locks=0, last_try_at=NOON + 30 * SECOND, locked_until=None))
    assert somebody.tries() == (0, 900)
    times = [NOON + 30 * SECOND] * 9
    assert codes_closed_until(one_more_wrong_code(times, NOON), NOON) == NOON + DAY
