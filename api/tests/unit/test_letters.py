"""What the emails say. The most important ones stand here in full, as the owner will read them."""

import re
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from itertools import product
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from enclave.alert_tables import Tell
from enclave.alerts.letters import Collected, Letter, Moment, Told, collected_as, write_letter
from enclave.auth.limits import LOCKS, MOST_WRONG_CODES, TRIES
from enclave.auth.sessions import AuthMethod
from enclave.auth.sign_in import WRONG_CODES_UNTIL_THE_TRIPWIRE, Mistake
from enclave.events import Kind
from enclave.ip import THIS_PC
from enclave.jobs import JobName

COLOMBO = ZoneInfo("Asia/Colombo")
QUARTER_PAST_TEN = datetime(2027, 1, 1, 4, 45, 42, 123456, tzinfo=UTC)
NINE_TOMORROW = datetime(2027, 1, 2, 3, 30, tzinfo=UTC)

NOTHING_SINCE = Moment(
    must_change_password=False,
    password_changed_since=False,
    job_works_again=False,
    app_codes_closed_until=None,
)
ALARM_IS_ON = replace(NOTHING_SINCE, must_change_password=True)
PASSWORD_CHANGED = replace(NOTHING_SINCE, password_changed_since=True)
WORKS_AGAIN = replace(NOTHING_SINCE, job_works_again=True)
CODES_CLOSED = replace(NOTHING_SINCE, app_codes_closed_until=NINE_TOMORROW)
EVERY_MOMENT = [
    Moment(must_change, changed, works, closed_until)
    for must_change, changed, works, closed_until in product(
        [False, True], [False, True], [False, True], [None, NINE_TOMORROW]
    )
]

APP, PAPER = AuthMethod.APP_CODE, AuthMethod.RECOVERY_CODE
# Nobody looked at the code, because codes from the app were refused
NOT_LOOKED_AT = "app_codes_closed"
STRANGER = "203.0.113.7"


def told(
    kind: str,
    details: Any = None,
    *,
    seq: int = 12,
    at: datetime = QUARTER_PAST_TEN,
    ip: str | None = None,
) -> Told:
    return Told(seq=seq, kind=kind, at=at, ip=ip, details={} if details is None else details)


def refused(
    reason: str,
    *,
    minute: int = 0,
    method: AuthMethod = APP,
    ip: str | None = None,
    locked_minutes: int | None = None,
) -> Told:
    """A wrong sign-in. With `locked_minutes` it was the fifth one from its address."""
    details: dict[str, Any] = {"reason": reason, "method": method}
    return told(
        Kind.SIGN_IN_REFUSED if locked_minutes is None else Kind.ADDRESS_LOCKED,
        details if locked_minutes is None else {**details, "locked_minutes": locked_minutes},
        seq=12 + minute,
        at=QUARTER_PAST_TEN + timedelta(minutes=minute),
        ip=ip,
    )


def blocked(*, minute: int = 0, ip: str | None = None) -> Told:
    """Somebody tried it from an address that was locked."""
    at = QUARTER_PAST_TEN + timedelta(minutes=minute)
    return told(Kind.ADDRESS_BLOCKED, {"method": APP}, seq=12 + minute, at=at, ip=ip)


def letter(*about: Told, moment: Moment = NOTHING_SINCE) -> Letter:
    return write_letter(about, moment, COLOMBO)


def every_kind_that_is_told() -> Iterator[Told]:
    """One good entry of each kind, and for a wrong sign-in each reason with each method."""
    for kind in Kind:
        if kind in (Kind.SIGN_IN_REFUSED, Kind.ADDRESS_LOCKED):
            for reason, method in product([*Mistake, NOT_LOOKED_AT], AuthMethod):
                minutes = 60 if kind is Kind.ADDRESS_LOCKED else None
                yield refused(reason, method=method, ip=STRANGER, locked_minutes=minutes)
        elif kind is Kind.JOB_FAILED:
            yield from (told(kind, {"job": job}) for job in JobName)
        elif kind is Kind.MANY_ADDRESSES:
            yield told(kind, {"addresses": 1_234_567, "tries": 12_345_678})
        elif kind.alert is not Tell.NEVER:
            yield told(kind, {"method": APP, "codes_left": 9, "only_new_password": False}, ip=STRANGER)


# The whole text


def test_one_wrong_password() -> None:
    assert (letter(refused("wrong_password")).subject, letter(refused("wrong_password")).text) == (
        "Wrong sign-in",
        """\
Somebody tried to sign in to your Enclave. The password was wrong.

When: Friday, 1 January 2027, 10:15:42 (Asia/Colombo)

Nobody got in with that. You have to do nothing.

Enclave never puts a link into an email. An email with a link is a fake. Open Enclave the way you always do.
""",
    )


def test_ten_wrong_passwords_in_one_email() -> None:
    ten = letter(*(refused("wrong_password", minute=minute) for minute in range(10)))
    assert (ten.subject, ten.text) == (
        "10 wrong sign-ins",
        """\
Somebody tried to sign in to your Enclave 10 times. Each time, the password was wrong.

First: Friday, 1 January 2027, 10:15:42 (Asia/Colombo)
Last: Friday, 1 January 2027, 10:24:42 (Asia/Colombo)

Nobody got in with that. You have to do nothing.

Enclave never puts a link into an email. An email with a link is a fake. Open Enclave the way you always do.
""",
    )


def test_the_right_password_with_a_wrong_code() -> None:
    assert (letter(refused("wrong_code")).subject, letter(refused("wrong_code")).text) == (
        "Your right password, with a wrong code",
        """\
Somebody typed your right password, but a wrong code. Nobody got in with that.

When: Friday, 1 January 2027, 10:15:42 (Asia/Colombo)

If that was you, you have to do nothing.

If not, sign everybody out at once: on the sign-in page, type your right password with a wrong code, \
three times. Then sign in with a right code at once, and Enclave asks for a new password. \
If the page says that this device is locked, take another one, or wait until the time is over. \
If that does not work, switch Enclave off where it runs. \
If a newer email from Enclave says something else, do what the newer one says.

Enclave never puts a link into an email. An email with a link is a fake. Open Enclave the way you always do.
""",
    )


def test_the_tripwire() -> None:
    """It fired at the third wrong code, and the address is the one of that code."""
    details = {"reason": "wrong_code", "method": APP}
    fired = letter(told(Kind.TRIPWIRE_FIRED, details, ip=STRANGER), moment=ALARM_IS_ON)
    assert (fired.subject, fired.text) == (
        "Somebody has your password",
        """\
Your right password came with a wrong code, for the third time in a row. Enclave signed out everybody.

When: Friday, 1 January 2027, 10:15:42 (Asia/Colombo)
From: 203[.]0[.]113[.]7

Enclave waits for a new password, and who signs in first chooses it. \
So sign in now, and choose it yourself. \
If the page says that this device is locked, take another one, or wait until the time is over. \
If you can't get in any more, switch Enclave off where it runs.

Enclave never puts a link into an email. An email with a link is a fake. Open Enclave the way you always do.
""",
    )


def test_an_address_was_locked() -> None:
    locked = letter(refused("wrong_password", ip=STRANGER, locked_minutes=15))
    assert (locked.subject, locked.text) == (
        "An address was locked",
        """\
Somebody tried to sign in to your Enclave. The password was wrong. \
It was the fifth try from the same address, so this address was locked for 15 minutes.

When: Friday, 1 January 2027, 10:15:42 (Asia/Colombo)
From: 203[.]0[.]113[.]7

Nobody got in with that, and you can still sign in from every other address. \
If that was you, wait until the time is over, or take another device. If not, you have to do nothing.

Enclave never puts a link into an email. An email with a link is a fake. Open Enclave the way you always do.
""",
    )


def test_five_locks_and_a_blocked_one_in_one_email() -> None:
    five = [
        refused("wrong_password", minute=number, ip=f"203.0.113.{number}", locked_minutes=15)
        for number in range(5)
    ]
    six = letter(*five, blocked(minute=7, ip="203.0.113.0"))
    assert (six.subject, six.text) == (
        "Addresses were locked 5 times",
        """\
Addresses were locked 5 times, each time after the fifth wrong try from there. \
An address tried to sign in to your Enclave again, while it was locked. Enclave did not even look at that.

First: Friday, 1 January 2027, 10:15:42 (Asia/Colombo)
Last: Friday, 1 January 2027, 10:22:42 (Asia/Colombo)
From: 5 addresses

Nobody got in with that, and you can still sign in from every other address. \
If that was you, wait until the time is over, or take another device. If not, you have to do nothing.

Enclave never puts a link into an email. An email with a link is a fake. Open Enclave the way you always do.
""",
    )


def test_codes_from_the_app_are_refused() -> None:
    """The owner must learn three things: also right codes are refused, until when, and what works."""
    details = {"reason": "wrong_code", "method": APP, "closed_minutes": 1365}
    closed = letter(told(Kind.APP_CODES_CLOSED, details, ip=STRANGER), moment=CODES_CLOSED)
    assert (closed.subject, closed.text) == (
        "Codes from your app are refused",
        """\
Your right password came with a wrong code, for the tenth time in 24 hours. Nobody got in with that.

When: Friday, 1 January 2027, 10:15:42 (Asia/Colombo)
From: 203[.]0[.]113[.]7

After ten wrong codes, Enclave refuses every code from the app until \
Saturday, 2 January 2027, 09:00:00 (Asia/Colombo), also the right ones. \
If you want to sign in before that, a recovery code works.

If that was you, you have to do nothing.

If not, sign everybody out at once: on the sign-in page, type your right password with a wrong code, \
three times. Then sign in with a recovery code at once, and Enclave asks for a new password. \
With the new password, codes from the app work again. \
If the page says that this device is locked, take another one, or wait until the time is over. \
If that does not work, switch Enclave off where it runs. \
If a newer email from Enclave says something else, do what the newer one says.

Enclave never puts a link into an email. An email with a link is a fake. Open Enclave the way you always do.
""",
    )


def test_the_right_password_while_codes_from_the_app_are_refused() -> None:
    """It can be the owner with a right code. With the words for any wrong sign-in, they would never know
    why it fails."""
    one = letter(refused(NOT_LOOKED_AT, ip=STRANGER), moment=replace(CODES_CLOSED, must_change_password=True))
    assert (one.subject, one.text) == (
        "Your right password, but codes from the app are refused",
        """\
Somebody tried to sign in to your Enclave. The password was right. \
Enclave refused the code without looking at it, so nobody knows if the code was right. \
Nobody got in with that.

When: Friday, 1 January 2027, 10:15:42 (Asia/Colombo)
From: 203[.]0[.]113[.]7

After ten wrong codes, Enclave refuses every code from the app until \
Saturday, 2 January 2027, 09:00:00 (Asia/Colombo), also the right ones. \
If you want to sign in before that, a recovery code works.

Enclave waits for a new password, and who signs in first chooses it. \
So sign in now with a recovery code, and choose it yourself. \
With the new password, codes from the app work again. \
If the page says that this device is locked, take another one, or wait until the time is over. \
If you can't get in any more, switch Enclave off where it runs.

Enclave never puts a link into an email. An email with a link is a fake. Open Enclave the way you always do.
""",
    )


def test_very_many_addresses() -> None:
    many = letter(told(Kind.MANY_ADDRESSES, {"addresses": 179, "tries": 712}))
    assert (many.subject, many.text) == (
        "Very many addresses tried to sign in",
        """\
More than 20 addresses tried to sign in to your Enclave in 24 hours. \
This email is about 179 of them, with 712 tries.

When: Friday, 1 January 2027, 10:15:42 (Asia/Colombo)

Nobody got in with that. You have to do nothing. \
As long as it goes on, your log gets one entry an hour for all of them together.

Enclave never puts a link into an email. An email with a link is a fake. Open Enclave the way you always do.
""",
    )


# Every kind has its own words


def test_each_kind_has_its_own_text() -> None:
    subjects: dict[str, str] = {}
    for one in every_kind_that_is_told():
        # The first one of each kind: with the right password, a lock has the same subject as a wrong sign-in
        subjects.setdefault(one.kind, letter(one).subject)
    general = letter(told("from_a_later_version")).subject
    assert set(subjects) == {kind for kind in Kind if kind.alert is not Tell.NEVER}
    assert len(set(subjects.values())) == len(subjects) and general not in subjects.values()


@pytest.mark.parametrize("locked_minutes", [None, 15])
@pytest.mark.parametrize("method", [APP, PAPER])
def test_each_mistake_has_its_own_sentence(method: AuthMethod, locked_minutes: int | None) -> None:
    reasons = [*Mistake, NOT_LOOKED_AT, "from_a_later_version"]
    texts = {letter(refused(one, method=method, locked_minutes=locked_minutes)).text for one in reasons}
    assert len(texts) == len(reasons)


def test_each_lock_says_how_long_it_lasts() -> None:
    """And the numbers that stand in the emails as words are those of the rules."""
    minutes = [int(lock.total_seconds() // 60) for lock in LOCKS]
    texts = [letter(refused("wrong_password", locked_minutes=one)).text for one in minutes]
    for text, words in zip(texts, ["15 minutes", "1 hour", "24 hours"], strict=True):
        assert f"this address was locked for {words}." in text
    assert (TRIES, MOST_WRONG_CODES, WRONG_CODES_UNTIL_THE_TRIPWIRE) == (5, 10, 3)


def test_each_job_has_a_name() -> None:
    texts = {letter(told(Kind.JOB_FAILED, {"job": job})).text for job in [*JobName, "from_a_later_version"]}
    assert len(texts) == len(JobName) + 1


@pytest.mark.parametrize(
    ("entry", "words"),
    [
        (told(Kind.AUTHENTICATOR_ADDED), "the setup was finished. Alerts come to this address."),
        (
            told(Kind.SIGNED_IN, {"method": APP}),
            "signed in to your Enclave, with your password and a code from your app.",
        ),
        (told(Kind.RECOVERY_CODE_USED, {"codes_left": 9}), "a recovery code. After that, 9 codes were left."),
        (told(Kind.RECOVERY_CODE_USED, {"codes_left": 1}), "a recovery code. After that, 1 code was left."),
        (told(Kind.RECOVERY_CODE_USED, {"codes_left": 0}), "a recovery code. After that, no code was left."),
        (told(Kind.PASSWORD_CHANGED), "and everybody else was signed out."),
        (told(Kind.TEST_ALERT), 'pressed "Send test alert"'),
        (told(Kind.JOB_FAILED, {"job": "deliver_alerts"}), "it failed each time: sending alerts."),
        (refused("wrong_email"), "The email address was wrong."),
        (refused("used_code"), "but a code from the app that was used before."),
        (refused("wrong_code", method=PAPER), "but a wrong recovery code."),
        (refused("used_code", method=PAPER), "but a recovery code that was used before."),
        (blocked(), "again, while it was locked. Enclave did not even look at that."),
        (told(Kind.MANY_ADDRESSES, {"addresses": 1, "tries": 1}), "about 1 of them, with 1 try."),
    ],
    ids=lambda value: value if isinstance(value, str) else None,
)
def test_what_happened_in_plain_words(entry: Told, words: str) -> None:
    assert words in letter(entry).text


def test_a_wrong_email_address_says_nothing_about_the_password() -> None:
    assert "password" not in letter(refused("wrong_email")).text


# More than one wrong sign-in in one email


@pytest.mark.parametrize(
    ("reasons", "words"),
    [
        (["wrong_email"] * 2, "2 times. Each time, the email address was wrong."),
        (
            ["wrong_email", "wrong_password"],
            "2 times. Each time, the email address or the password was wrong.",
        ),
        (["wrong_password", "setup_not_finished"], "2 times.\n"),
        (["wrong_code"] * 2, "your right password 2 times, but each time a wrong code."),
        (["wrong_code", "used_code"], "2 times, but each time a code that was wrong or used before."),
    ],
    ids=lambda value: None if isinstance(value, str) else "+".join(value),
)
def test_a_group_says_what_was_wrong(reasons: list[str], words: str) -> None:
    group = letter(*(refused(reason, minute=minute) for minute, reason in enumerate(reasons)))
    assert words in group.text and "Nobody got in with that." in group.text
    assert "2" in group.subject


# Each with its subject, and with what it says before the lines about when and from where
MIXED = [
    (
        [refused(NOT_LOOKED_AT), refused(NOT_LOOKED_AT, minute=1)],
        "Your right password 2 times, but codes from the app are refused",
        "Somebody tried to sign in to your Enclave 2 times. Each time, the password was right."
        " Enclave refused the codes without looking at them, so nobody knows if the codes were right."
        " Nobody got in with that.",
    ),
    (
        [
            *(refused("wrong_password", minute=number) for number in range(10)),
            refused(NOT_LOOKED_AT, minute=10),
        ],
        "11 wrong sign-ins, 1 of them with your right password",
        "Somebody tried to sign in to your Enclave 11 times. 10 times, the password was wrong."
        " 1 time, the password was right."
        " Enclave refused the code without looking at it, so nobody knows if the code was right."
        " Nobody got in with that.",
    ),
    (
        [refused(NOT_LOOKED_AT, locked_minutes=60)],
        "Your right password, but codes from the app are refused",
        "Somebody tried to sign in to your Enclave. The password was right."
        " Enclave refused the code without looking at it, so nobody knows if the code was right."
        " It was the fifth try from the same address, so this address was locked for 1 hour."
        " Nobody got in with that.",
    ),
    (
        [
            refused("wrong_password", locked_minutes=15),
            refused(NOT_LOOKED_AT, minute=1, locked_minutes=15),
            refused(NOT_LOOKED_AT, minute=2, locked_minutes=15),
            blocked(minute=3),
            blocked(minute=4),
        ],
        "Addresses were locked 3 times, 2 of them with your right password",
        "Addresses were locked 3 times, each time after the fifth wrong try from there."
        " 2 times, the password was right."
        " Enclave refused the codes without looking at them, so nobody knows if the codes were right."
        " 2 addresses tried to sign in to your Enclave again, while they were locked."
        " Enclave did not even look at that. Nobody got in with that.",
    ),
]


@pytest.mark.parametrize(("entries", "subject", "what_happened"), MIXED, ids=lambda value: None)
def test_the_right_password_never_hides_among_the_others(
    entries: list[Told], subject: str, what_happened: str
) -> None:
    one = letter(*entries, moment=CODES_CLOSED)
    assert (one.subject, one.text.split("\n\n")[0]) == (subject, what_happened)
    # Until when, and what works
    assert "every code from the app until Saturday, 2 January 2027, 09:00:00 (Asia/Colombo)" in one.text
    assert "a recovery code works." in one.text


@pytest.mark.parametrize(
    ("entries", "subject", "what_happened"),
    [
        (
            [blocked(), blocked(minute=1)],
            "2 locked addresses tried again",
            "2 addresses tried to sign in to your Enclave again, while they were locked."
            " Enclave did not even look at that.",
        ),
        (
            [refused("wrong_email", locked_minutes=15), blocked(minute=1)],
            "An address was locked",
            "An address was locked, after the fifth wrong try from there."
            " An address tried to sign in to your Enclave again, while it was locked."
            " Enclave did not even look at that.",
        ),
        (
            [refused("wrong_code"), refused("wrong_code", minute=1, locked_minutes=15)],
            "Your right password, 2 times with a wrong code",
            "Somebody typed your right password 2 times, but each time a wrong code."
            " 1 time, the address was locked after that. Nobody got in with that.",
        ),
        (
            [refused("used_code", locked_minutes=24 * 60)],
            "Your right password, with a wrong code",
            "Somebody typed your right password, but a code from the app that was used before."
            " It was the fifth try from the same address, so this address was locked for 24 hours."
            " Nobody got in with that.",
        ),
        (
            [told(Kind.TRIPWIRE_FIRED, {"reason": "wrong_code", "locked_minutes": 15})],
            "Somebody has your password",
            "Your right password came with a wrong code, for the third time in a row."
            " Enclave signed out everybody."
            " It was the fifth try from the same address, so this address was locked for 15 minutes.",
        ),
        (
            [told(Kind.APP_CODES_CLOSED, {"reason": "wrong_code", "locked_minutes": 15})],
            "Codes from your app were refused",
            "Your right password came with a wrong code, for the tenth time in 24 hours."
            " It was the fifth try from the same address, so this address was locked for 15 minutes."
            " Nobody got in with that.",
        ),
    ],
    ids=lambda value: None,
)
def test_a_lock_is_never_forgotten(entries: list[Told], subject: str, what_happened: str) -> None:
    one = letter(*entries)
    assert (one.subject, one.text.split("\n\n")[0]) == (subject, what_happened)


def test_what_is_collected_together() -> None:
    right, others = {"wrong_code", "used_code"}, {NOT_LOOKED_AT, "from_a_later_version"}
    for reason in {*Mistake, *others}:
        is_right = reason in right
        alone, with_a_lock = collected_as(refused(reason)), collected_as(refused(reason, locked_minutes=15))
        assert alone is (Collected.RIGHT_PASSWORD if is_right else Collected.OTHER_SIGN_INS), reason
        # A lock hides no try with the right password. These two go together
        assert with_a_lock is (Collected.RIGHT_PASSWORD if is_right else Collected.LOCKS), reason
    assert collected_as(blocked()) is Collected.LOCKS
    nothing_useful: list[Any] = [
        {},
        [],
        None,
        {"reason": None},
        {"reason": ["wrong_code"]},
        {"reason": "new"},
    ]
    for details in nothing_useful:
        assert collected_as(Told(1, Kind.SIGN_IN_REFUSED, QUARTER_PAST_TEN, None, details)) is (
            Collected.OTHER_SIGN_INS
        )
    for kind in set(Kind) - {Kind.SIGN_IN_REFUSED, Kind.ADDRESS_LOCKED, Kind.ADDRESS_BLOCKED}:
        # The tripwire and the limit for the account have a reason too, and they must never wait
        assert collected_as(told(kind, {"reason": "wrong_code"})) is None


# From where


@pytest.mark.parametrize(
    ("addresses", "line"),
    [
        ([STRANGER], "From: 203[.]0[.]113[.]7"),
        ([STRANGER] * 3, "From: 203[.]0[.]113[.]7"),
        ([STRANGER, "198.51.100.1", STRANGER, THIS_PC], "From: 3 addresses"),
        ([THIS_PC], "From: the PC where Enclave runs"),
        (["2001:db8:1:2::/64"], "From: 2001:db8:1:2::/64"),
        (["fd7a:115c:a1e0::5"], "From: fd7a:115c:a1e0::5"),
        # From before this feature. So nobody can say where all of them came from
        ([None], None),
        ([STRANGER, None], None),
        # Who changed the log could have written anything
        (["https://evil.example.com"], None),
        (["evil.example.com"], None),
        (["2001:db8::1%evil.example.com"], None),
        ([STRANGER, "call 0771234567"], None),
    ],
    ids=str,
)
def test_the_line_from(addresses: list[str | None], line: str | None) -> None:
    one = letter(*(refused("wrong_password", minute=number, ip=ip) for number, ip in enumerate(addresses)))
    when_and_from = one.text.split("\n\n")[1].splitlines()
    assert [part for part in when_and_from if part.startswith("From")] == ([line] if line else [])
    assert "evil" not in one.text and LINKS.search(one.text) is None


def test_everything_that_came_from_outside_says_from_where() -> None:
    for entry in every_kind_that_is_told():
        text = letter(entry).text
        # What Enclave does by itself comes from nowhere, and very many addresses have no single one
        from_nowhere = entry.kind in (Kind.JOB_FAILED, Kind.MANY_ADDRESSES)
        assert ("\nFrom: 203[.]0[.]113[.]7\n" in text) is not from_nowhere, entry.kind


# The advice fits the moment

ABOUT_THE_PASSWORD = [
    told(Kind.SIGNED_IN, {"method": APP}),
    told(Kind.RECOVERY_CODE_USED, {"codes_left": 9}),
    told(Kind.TRIPWIRE_FIRED, {"reason": "wrong_code", "method": APP}),
    told(Kind.TEST_ALERT),
    refused("wrong_code"),
    refused("used_code", method=PAPER),
    refused("wrong_code", locked_minutes=15),
]
# These are about the time when codes from the app were refused
ABOUT_THE_LIMIT = [
    told(Kind.APP_CODES_CLOSED, {"reason": "wrong_code", "method": APP}),
    refused(NOT_LOOKED_AT),
    refused(NOT_LOOKED_AT, locked_minutes=15),
]
THE_BRAKE = "three times. Then sign in with a right code at once"
SIGN_IN_NOW = "So sign in now, and choose it yourself."
THE_BRAKE_ON_PAPER = "three times. Then sign in with a recovery code at once"
SIGN_IN_NOW_ON_PAPER = "So sign in now with a recovery code, and choose it yourself."
CHANGED = "Your password was changed after that. If you changed it, you have to do nothing."
EVERY_ADVICE = (THE_BRAKE, SIGN_IN_NOW, THE_BRAKE_ON_PAPER, SIGN_IN_NOW_ON_PAPER, CHANGED)
REFUSED_UNTIL = "Enclave refuses every code from the app until Saturday, 2 January 2027, 09:00:00"


@pytest.mark.parametrize("entry", [*ABOUT_THE_PASSWORD, *ABOUT_THE_LIMIT], ids=lambda entry: entry.kind)
@pytest.mark.parametrize(
    ("moment", "advice"),
    [
        (NOTHING_SINCE, THE_BRAKE),
        # Here the brake does nothing, and who types wrong codes first could be too late
        (ALARM_IS_ON, SIGN_IN_NOW),
        # Here the brake would only fire the tripwire once more
        (PASSWORD_CHANGED, CHANGED),
        # The password was changed, and then the tripwire has fired again
        (replace(ALARM_IS_ON, password_changed_since=True), SIGN_IN_NOW),
        # A right code from the app would not work now
        (CODES_CLOSED, THE_BRAKE_ON_PAPER),
        (replace(CODES_CLOSED, must_change_password=True), SIGN_IN_NOW_ON_PAPER),
        # The codes were closed once more, after the new password. Another email is about that
        (replace(CODES_CLOSED, password_changed_since=True), CHANGED),
    ],
    ids=[
        "nothing since",
        "the alarm is on",
        "password changed",
        "alarm after the change",
        "codes closed",
        "codes closed and alarm",
        "codes closed after the change",
    ],
)
def test_what_to_do_about_the_password(entry: Told, moment: Moment, advice: str) -> None:
    text = letter(entry, moment=moment).text
    assert [one for one in EVERY_ADVICE if one in text] == [advice]
    assert (REFUSED_UNTIL in text) is (advice in (THE_BRAKE_ON_PAPER, SIGN_IN_NOW_ON_PAPER))
    assert "switch Enclave off where it runs" in text
    # Who mistyped before the brake may be locked then
    assert ("this device is locked, take another one" in text) is (advice != CHANGED)


@pytest.mark.parametrize("entry", ABOUT_THE_LIMIT, ids=lambda entry: entry.kind)
@pytest.mark.parametrize("moment", [NOTHING_SINCE, ALARM_IS_ON, PASSWORD_CHANGED])
def test_an_email_that_comes_late_does_not_say_refused_until_yesterday(entry: Told, moment: Moment) -> None:
    one = letter(entry, moment=moment)
    assert "refused" in one.subject and " are refused" not in one.subject
    assert "every code from the app, also the right ones. Now they work again." in one.text
    assert "until" not in one.text.replace("wait until the time is over", "")


@pytest.mark.parametrize("entry", ABOUT_THE_PASSWORD, ids=lambda entry: entry.kind)
def test_who_never_heard_of_the_limit_does_not_hear_that_it_is_over(entry: Told) -> None:
    for moment in (NOTHING_SINCE, ALARM_IS_ON, PASSWORD_CHANGED):
        assert "work again" not in letter(entry, moment=moment).text


@pytest.mark.parametrize(
    "entry",
    [
        told(Kind.AUTHENTICATOR_ADDED),
        told(Kind.PASSWORD_CHANGED),
        refused("wrong_password"),
        refused("wrong_email"),
        refused("wrong_password", locked_minutes=15),
        blocked(),
        told(Kind.MANY_ADDRESSES, {"addresses": 2, "tries": 3}),
        told("from_a_later_version"),
    ],
    ids=lambda entry: entry.kind,
)
def test_the_others_say_the_same_at_every_moment(entry: Told) -> None:
    assert len({letter(entry, moment=moment) for moment in EVERY_MOMENT}) == 1


def test_who_used_a_recovery_code_has_the_whole_list() -> None:
    for moment in EVERY_MOMENT:
        text = letter(told(Kind.RECOVERY_CODE_USED, {"codes_left": 9}), moment=moment).text
        assert "that person also has your list of recovery codes" in text


def test_a_job_that_failed_says_if_it_works_again() -> None:
    def about(job: JobName, moment: Moment) -> str:
        return letter(told(Kind.JOB_FAILED, {"job": job}), moment=moment).text

    assert "It works again. You have to do nothing." in about(JobName.LOOK_FOR_LEFT_JOBS, WORKS_AGAIN)
    assert "Look if all parts of Enclave run." in about(JobName.LOOK_FOR_LEFT_JOBS, NOTHING_SINCE)
    # The reader has this email, so an email has arrived. But perhaps not all of them
    for moment in (WORKS_AGAIN, NOTHING_SINCE):
        text = about(JobName.DELIVER_ALERTS, moment)
        assert "It works again, because this email has arrived." in text
        assert "which alerts still wait" in text and "Look if all parts" not in text


# The time


@pytest.mark.parametrize(
    ("zone", "at", "words"),
    [
        ("Asia/Colombo", "2026-12-31T18:40:05+00:00", "Friday, 1 January 2027, 00:10:05 (Asia/Colombo)"),
        ("America/New_York", "2027-01-01T00:10:05+00:00", "Thursday, 31 December 2026, 19:10:05"),
        # Summer time
        ("Europe/Berlin", "2027-07-01T22:30:00+00:00", "Friday, 2 July 2027, 00:30:00 (Europe/Berlin)"),
    ],
)
def test_the_time_is_the_one_of_the_owner(zone: str, at: str, words: str) -> None:
    about = told(Kind.PASSWORD_CHANGED, at=datetime.fromisoformat(at))
    assert f"When: {words}" in write_letter([about], NOTHING_SINCE, ZoneInfo(zone)).text


# Nothing breaks it, and nothing gets in

# What a mail program turns into a link, or a phone into a number to call
LINKS = re.compile(r"https?:|://|www|@|\w\.\w|\d{7}|\d[\d -]{7,}\d", re.IGNORECASE)
EVIL = "https://evil.example.com/x"


def test_no_email_has_anything_that_turns_into_a_link() -> None:
    assert all(LINKS.search(text) for text in ("go to evil.example.com", "anna@home", "call 0771234567"))
    for entry, moment in product([*every_kind_that_is_told(), told("new_kind")], EVERY_MOMENT):
        one = letter(entry, moment=moment)
        for text in (one.subject, one.text):
            assert LINKS.search(text) is None and text.isascii()
        assert "\n" not in one.subject
        assert one.text.endswith("Open Enclave the way you always do.\n")


@pytest.mark.parametrize(
    "details",
    [
        [],
        [EVIL],
        EVIL,
        None,
        7,
        {},
        {"reason": EVIL, "method": EVIL, "codes_left": EVIL, "job": EVIL, "locked_minutes": EVIL},
        {"reason": [EVIL], "method": {EVIL: EVIL}, "codes_left": [EVIL], "job": {"a": EVIL}},
        {"reason": None, "method": None, "codes_left": None, "job": None, "locked_minutes": None},
        {"codes_left": 1.5, "reason": 7, "method": True, "job": 0, "locked_minutes": [15]},
        {"addresses": EVIL, "tries": [EVIL], "locked_minutes": {EVIL: 15}},
        {"addresses": None, "tries": True, "locked_minutes": 1e9},
        # A phone would take such a number for one to call
        {
            "addresses": 94771234567,
            "tries": 94771234567,
            "codes_left": 94771234567,
            "locked_minutes": 94771234567,
        },
    ],
    ids=str,
)
@pytest.mark.parametrize("kind", [*Kind, "new_kind", EVIL, ""])
def test_broken_details_still_make_an_email(kind: str, details: Any) -> None:
    one = letter(Told(12, kind, QUARTER_PAST_TEN, EVIL, details))
    assert LINKS.search(one.subject + one.text) is None
    assert one.subject and "When: Friday, 1 January 2027" in one.text
    if kind in (Kind.SIGN_IN_REFUSED, Kind.ADDRESS_LOCKED, Kind.ADDRESS_BLOCKED):
        # Nobody knows what was wrong, so nothing may be said about the password
        assert "password" not in one.subject + one.text
    if kind == Kind.SIGN_IN_REFUSED:
        assert "More about it is in your log." in one.text


def test_a_kind_of_a_later_version_names_its_entry() -> None:
    one = letter(told("from_a_later_version", seq=4711))
    assert one.subject == "Something happened"
    assert "entry 4711 in your log" in one.text and "from_a_later_version" not in one.text


# The number of the email


def test_the_same_entries_have_the_same_message_id_and_others_another() -> None:
    first, second = refused("wrong_code"), refused("wrong_code", minute=1)
    same = letter(first)
    # Also when the advice is another one now, because it is the same email once more
    assert letter(first, moment=ALARM_IS_ON).message_id == same.message_id
    assert re.fullmatch(r"<[0-9-]+@enclave\.invalid>", same.message_id)
    others = [
        letter(second),
        letter(first, second),
        # The same number in another Enclave. Two entries never have exactly the same time
        letter(replace(first, at=first.at + timedelta(microseconds=1))),
    ]
    assert len({one.message_id for one in [same, *others]}) == 4
