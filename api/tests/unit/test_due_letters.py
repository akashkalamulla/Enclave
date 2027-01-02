"""Which emails may go out now. No database, no mail server, and no real waiting."""

from collections.abc import Collection, Mapping
from datetime import UTC, datetime, timedelta

import pytest

from enclave.alerts.due import Due, Waiting, due_letters
from enclave.alerts.letters import Collected, Told
from enclave.events import Kind

NOW = datetime(2027, 1, 1, 12, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
NEXT_YEAR = NOW + timedelta(days=365)

WRONG, RIGHT, NOT_LOOKED_AT = "wrong_password", "wrong_code", "app_codes_closed"
# The fifth try, with the right password
RIGHT_AND_LOCKED = "address_locked with the right password"


def told(seq: int, what: str, at: datetime = NOW) -> Told:
    """`what` is a kind, or for a wrong sign-in the reason."""
    kind, details = Kind.SIGN_IN_REFUSED, {"reason": what}
    # One word is a kind and also a reason. So only its class says what is meant
    if isinstance(what, Kind):
        kind, details = what, {}
    elif what == RIGHT_AND_LOCKED:
        kind, details = Kind.ADDRESS_LOCKED, {"reason": RIGHT}
    return Told(seq, kind, at, ip=None, details=details)


def new(seq: int, what: str, at: datetime = NOW) -> Waiting:
    return Waiting(told(seq, what, at), attempts=0, next_try_at=None)


def tried(
    seq: int, what: str, next_try_at: datetime, *, attempts: int = 1, at: datetime = NOW - 2 * MINUTE
) -> Waiting:
    return Waiting(told(seq, what, at), attempts=attempts, next_try_at=next_try_at)


def due(
    *waiting: Waiting, delivered: Mapping[Collected, Collection[datetime]] | None = None, now: datetime = NOW
) -> list[Due]:
    return due_letters(waiting, delivered or {}, now)


def numbers(letters: list[Due]) -> list[list[int]]:
    return [[one.seq for one in letter.told] for letter in letters]


# One email for each entry


def test_nothing_waits() -> None:
    assert due() == []


def test_each_entry_has_its_own_email_and_goes_out_at_once() -> None:
    letters = due(new(1, Kind.SIGNED_IN), new(2, Kind.SIGNED_IN), new(3, "from_a_later_version"))
    assert numbers(letters) == [[1], [2], [3]]
    assert [letter.attempts for letter in letters] == [0, 0, 0]


def test_after_a_try_it_waits_for_the_next_one() -> None:
    assert due(tried(1, Kind.SIGNED_IN, NOW + MINUTE)) == []
    assert numbers(due(tried(1, Kind.SIGNED_IN, NOW))) == [[1]]
    # It holds nobody else back
    assert numbers(due(tried(1, Kind.SIGNED_IN, NOW + MINUTE), new(2, Kind.SIGNED_IN))) == [[2]]


def test_the_tripwire_comes_first_and_then_the_limit_for_the_account() -> None:
    letters = due(
        new(1, WRONG),
        new(2, Kind.SIGNED_IN),
        new(3, Kind.APP_CODES_CLOSED),
        new(4, Kind.TRIPWIRE_FIRED),
        new(5, RIGHT),
        new(6, Kind.MANY_ADDRESSES),
        new(7, Kind.ADDRESS_LOCKED),
    )
    assert numbers(letters) == [[4], [3], [1], [2], [5], [6], [7]]


# Wrong sign-ins are collected


@pytest.mark.parametrize(
    ("what", "kind"),
    [
        (WRONG, Collected.OTHER_SIGN_INS),
        (RIGHT, Collected.RIGHT_PASSWORD),
        (Kind.ADDRESS_LOCKED, Collected.LOCKS),
        (Kind.ADDRESS_BLOCKED, Collected.LOCKS),
    ],
)
def test_the_first_one_goes_out_at_once_and_the_next_ones_are_collected(what: str, kind: Collected) -> None:
    assert numbers(due(new(1, what))) == [[1]]
    ten = [new(seq, what, NOW + seq * MINUTE) for seq in range(2, 12)]
    last = {kind: [NOW]}
    assert due(*ten, delivered=last, now=NOW + 14.99 * MINUTE) == []
    (letter,) = due(*ten, delivered=last, now=NOW + 15 * MINUTE)
    assert numbers([letter]) == [list(range(2, 12))]


def test_the_first_try_with_the_right_password_does_not_wait_behind_wrong_ones() -> None:
    wrong = [new(seq, WRONG) for seq in range(2, 6)]
    last = {Collected.OTHER_SIGN_INS: [NOW - MINUTE]}
    assert numbers(due(*wrong, new(6, RIGHT), delivered=last)) == [[6]]
    # And then it has 15 minutes of its own
    both = last | {Collected.RIGHT_PASSWORD: [NOW]}
    waiting = [*wrong, new(7, RIGHT), new(8, "used_code")]
    assert due(*waiting, delivered=both) == []
    assert numbers(due(*waiting, delivered=both, now=NOW + 14 * MINUTE)) == [[2, 3, 4, 5]]
    assert numbers(due(*waiting, delivered=both, now=NOW + 15 * MINUTE)) == [[2, 3, 4, 5], [7, 8]]


def test_locks_have_15_minutes_of_their_own() -> None:
    wrong = {Collected.OTHER_SIGN_INS: [NOW - MINUTE]}
    locks = [new(2, Kind.ADDRESS_LOCKED), new(4, Kind.ADDRESS_BLOCKED), new(5, Kind.ADDRESS_LOCKED)]
    # They wait for no wrong password, and no wrong password waits for them
    assert numbers(due(new(1, WRONG), *locks, delivered=wrong)) == [[2, 4, 5]]
    assert numbers(due(new(1, WRONG), *locks, delivered={Collected.LOCKS: [NOW]})) == [[1]]


def test_a_lock_never_hides_a_try_with_the_right_password() -> None:
    """Otherwise it could wait 15 minutes, because somebody else was locked just before."""
    waiting = [new(1, Kind.ADDRESS_LOCKED), new(2, RIGHT_AND_LOCKED), new(3, RIGHT)]
    assert numbers(due(*waiting, delivered={Collected.LOCKS: [NOW]})) == [[2, 3]]


def test_after_the_limit_the_right_password_goes_with_the_wrong_ones() -> None:
    """Otherwise a thief could send an email of its own every 15 minutes, for days."""
    assert numbers(due(new(1, WRONG), new(2, NOT_LOOKED_AT), new(3, RIGHT))) == [[1, 2], [3]]


@pytest.mark.parametrize("kind", [Kind.TRIPWIRE_FIRED, Kind.APP_CODES_CLOSED, Kind.MANY_ADDRESSES])
def test_these_wait_for_nobody(kind: str) -> None:
    last = {group: [NOW] for group in Collected}
    waiting = [new(2, WRONG), new(3, RIGHT), new(4, kind), new(5, Kind.ADDRESS_LOCKED)]
    assert numbers(due(*waiting, delivered=last)) == [[4]]


def test_while_an_email_is_on_its_way_all_of_its_kind_wait() -> None:
    """A try is written down before the sending. So fast tries make one email, whatever the server does."""
    on_its_way = tried(1, WRONG, NOW + MINUTE)
    assert due(on_its_way, new(2, WRONG), new(3, WRONG)) == []
    # The other kind does not
    assert numbers(due(on_its_way, new(2, WRONG), new(3, RIGHT))) == [[3]]


def test_when_that_email_failed_all_go_together_and_count_as_tried() -> None:
    waiting = [tried(1, WRONG, NOW, attempts=3), new(2, WRONG), new(3, WRONG)]
    (letter,) = due(*waiting)
    assert (numbers([letter]), letter.attempts) == ([[1, 2, 3]], 3)


def test_two_hours_without_a_mail_server_are_one_email_for_each_kind() -> None:
    at_once, later = [new(1, WRONG, NOW), new(2, RIGHT, NOW)], []
    for seq in range(3, 99):
        later.append(new(seq, WRONG if seq % 2 else RIGHT, NOW + seq * MINUTE))
    assert numbers(due(*at_once)) == [[1], [2]]
    after_it = NOW + 120 * MINUTE
    waiting = [
        *(tried(one.told.seq, one.told.details["reason"], after_it, attempts=10) for one in at_once),
        *later,
    ]
    assert numbers(due(*waiting, now=after_it)) == [
        [1, *range(3, 99, 2)],
        [2, *range(4, 99, 2)],
    ]


# From when on it was allowed to go out. The delay of an email counts from there


def test_an_email_of_its_own_may_go_out_as_soon_as_it_has_happened() -> None:
    happened = NOW - 30 * MINUTE
    (letter,) = due(tried(1, Kind.SIGNED_IN, NOW, at=happened))
    assert letter.since == happened


def test_collected_ones_may_go_out_when_the_15_minutes_are_over() -> None:
    last = {Collected.OTHER_SIGN_INS: [NOW - 200 * MINUTE, NOW - 20 * MINUTE]}
    (soon_after,) = due(new(2, WRONG, NOW - 18 * MINUTE), new(3, WRONG), delivered=last)
    assert soon_after.since == NOW - 5 * MINUTE
    (long_after,) = due(new(2, WRONG, NOW - 3 * MINUTE), new(3, WRONG), delivered=last)
    assert long_after.since == NOW - 3 * MINUTE


# The clock was wrong


@pytest.mark.parametrize("what", [Kind.SIGNED_IN, WRONG])
def test_a_next_try_next_year_holds_nothing_back(what: str) -> None:
    assert numbers(due(tried(1, what, NEXT_YEAR))) == [[1]]


def test_an_email_that_was_delivered_next_year_holds_nothing_back() -> None:
    last = {Collected.OTHER_SIGN_INS: [NEXT_YEAR]}
    (letter,) = due(new(2, WRONG, NOW - MINUTE), delivered=last)
    assert letter.since == NOW - MINUTE
    # But it does not hide a true one
    last = {Collected.OTHER_SIGN_INS: [NOW - MINUTE, NEXT_YEAR]}
    assert due(new(2, WRONG), delivered=last) == []


def test_a_clock_that_steps_back_a_little_makes_no_second_email() -> None:
    for step in (timedelta(seconds=2), MINUTE):
        earlier = NOW - step
        assert due(tried(1, WRONG, NOW + 15 * MINUTE), new(2, WRONG), now=earlier) == []
        assert due(new(2, WRONG), delivered={Collected.OTHER_SIGN_INS: [NOW]}, now=earlier) == []
