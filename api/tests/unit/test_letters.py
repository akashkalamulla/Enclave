"""What the emails say. Four of them stand here in full, as the owner will read them."""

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
from enclave.auth.sessions import AuthMethod
from enclave.auth.sign_in import Mistake
from enclave.events import Kind
from enclave.jobs import JobName

COLOMBO = ZoneInfo("Asia/Colombo")
QUARTER_PAST_TEN = datetime(2027, 1, 1, 4, 45, 42, 123456, tzinfo=UTC)

NOTHING_SINCE = Moment(must_change_password=False, password_changed_since=False, job_works_again=False)
ALARM_IS_ON = replace(NOTHING_SINCE, must_change_password=True)
PASSWORD_CHANGED = replace(NOTHING_SINCE, password_changed_since=True)
WORKS_AGAIN = replace(NOTHING_SINCE, job_works_again=True)
EVERY_MOMENT = [Moment(*three) for three in product([False, True], repeat=3)]

APP, PAPER = AuthMethod.APP_CODE, AuthMethod.RECOVERY_CODE


def told(kind: str, details: Any = None, *, seq: int = 12, at: datetime = QUARTER_PAST_TEN) -> Told:
    return Told(seq=seq, kind=kind, at=at, details={} if details is None else details)


def refused(reason: str, *, minute: int = 0, method: AuthMethod = APP) -> Told:
    return told(
        Kind.SIGN_IN_REFUSED,
        {"reason": reason, "method": method},
        seq=12 + minute,
        at=QUARTER_PAST_TEN + timedelta(minutes=minute),
    )


def letter(*about: Told, moment: Moment = NOTHING_SINCE) -> Letter:
    return write_letter(about, moment, COLOMBO)


def every_kind_that_is_told() -> Iterator[Told]:
    """One good entry of each kind, and for a wrong sign-in each reason with each method."""
    for kind in Kind:
        if kind is Kind.SIGN_IN_REFUSED:
            for reason, method in product(Mistake, AuthMethod):
                yield told(kind, {"reason": reason, "method": method})
        elif kind is Kind.JOB_FAILED:
            yield from (told(kind, {"job": job}) for job in JobName)
        elif kind.alert is not Tell.NEVER:
            yield told(kind, {"method": APP, "codes_left": 9, "only_new_password": False})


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
If that does not work, switch Enclave off where it runs. \
If a newer email from Enclave says something else, do what the newer one says.

Enclave never puts a link into an email. An email with a link is a fake. Open Enclave the way you always do.
""",
    )


def test_the_tripwire() -> None:
    fired = letter(told(Kind.TRIPWIRE_FIRED, {"reason": "wrong_code", "method": APP}), moment=ALARM_IS_ON)
    assert (fired.subject, fired.text) == (
        "Somebody has your password",
        """\
Your right password came with a wrong code, three times in a row. Enclave signed out everybody.

When: Friday, 1 January 2027, 10:15:42 (Asia/Colombo)

Enclave waits for a new password, and who signs in first chooses it. \
So sign in now, and choose it yourself. \
If you can't get in any more, switch Enclave off where it runs.

Enclave never puts a link into an email. An email with a link is a fake. Open Enclave the way you always do.
""",
    )


# Every kind has its own words


def test_each_kind_has_its_own_text() -> None:
    subjects = {one.kind: letter(one).subject for one in every_kind_that_is_told()}
    general = letter(told("from_a_later_version")).subject
    assert set(subjects) == {kind for kind in Kind if kind.alert is not Tell.NEVER}
    assert len(set(subjects.values())) == len(subjects) and general not in subjects.values()


@pytest.mark.parametrize("method", [APP, PAPER])
def test_each_mistake_has_its_own_sentence(method: AuthMethod) -> None:
    texts = {letter(refused(reason, method=method)).text for reason in [*Mistake, "from_a_later_version"]}
    assert len(texts) == len(Mistake) + 1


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


def test_which_wrong_sign_ins_are_collected_together() -> None:
    assert {reason for reason in Mistake if collected_as(refused(reason)) is Collected.PASSWORD_RIGHT} == {
        Mistake.WRONG_CODE,
        Mistake.USED_CODE,
    }
    nothing_useful: list[Any] = [
        {},
        [],
        None,
        {"reason": None},
        {"reason": ["wrong_code"]},
        {"reason": "new"},
    ]
    for details in nothing_useful:
        broken = Told(1, Kind.SIGN_IN_REFUSED, QUARTER_PAST_TEN, details)
        assert collected_as(broken) is Collected.PASSWORD_WRONG
    for kind in set(Kind) - {Kind.SIGN_IN_REFUSED}:
        # The tripwire has a reason too, and it must never wait
        assert collected_as(told(kind, {"reason": "wrong_code"})) is None


# The advice fits the moment

ABOUT_THE_PASSWORD = [
    told(Kind.SIGNED_IN, {"method": APP}),
    told(Kind.RECOVERY_CODE_USED, {"codes_left": 9}),
    told(Kind.TRIPWIRE_FIRED, {"reason": "wrong_code", "method": APP}),
    told(Kind.TEST_ALERT),
    refused("wrong_code"),
    refused("used_code", method=PAPER),
]
THE_BRAKE = "type your right password with a wrong code, three times"
SIGN_IN_NOW = "So sign in now, and choose it yourself."
CHANGED = "Your password was changed after that. If you changed it, you have to do nothing."


@pytest.mark.parametrize("entry", ABOUT_THE_PASSWORD, ids=lambda entry: entry.kind)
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
    ],
    ids=["nothing since", "the alarm is on", "password changed", "alarm after the change"],
)
def test_what_to_do_about_the_password(entry: Told, moment: Moment, advice: str) -> None:
    text = letter(entry, moment=moment).text
    assert [one for one in (THE_BRAKE, SIGN_IN_NOW, CHANGED) if one in text] == [advice]
    assert "switch Enclave off where it runs" in text


@pytest.mark.parametrize(
    "entry",
    [
        told(Kind.AUTHENTICATOR_ADDED),
        told(Kind.PASSWORD_CHANGED),
        refused("wrong_password"),
        refused("wrong_email"),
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
        {"reason": EVIL, "method": EVIL, "codes_left": EVIL, "job": EVIL},
        {"reason": [EVIL], "method": {EVIL: EVIL}, "codes_left": [EVIL], "job": {"a": EVIL}},
        {"reason": None, "method": None, "codes_left": None, "job": None},
        {"codes_left": 1.5, "reason": 7, "method": True, "job": 0},
    ],
    ids=str,
)
@pytest.mark.parametrize("kind", [*Kind, "new_kind", EVIL, ""])
def test_broken_details_still_make_an_email(kind: str, details: Any) -> None:
    one = letter(Told(12, kind, QUARTER_PAST_TEN, details))
    assert LINKS.search(one.subject + one.text) is None
    assert one.subject and "When: Friday, 1 January 2027" in one.text
    if kind == Kind.SIGN_IN_REFUSED:
        # Nobody knows what was wrong, so nothing may be said about the password
        assert "password" not in one.subject + one.text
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
