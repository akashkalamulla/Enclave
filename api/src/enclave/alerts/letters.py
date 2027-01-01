"""What the emails say (D38). It knows no database and no mail server, so a test can read every email.

Each text keeps to these rules:
- What happened stands in the past, because an email can be late.
- No password, no code, no email address, no file name. From the log come only numbers, never words.
- Nothing that turns into a link. So the owner knows that an email with a link is a fake.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum, auto
from typing import Any, NamedTuple
from zoneinfo import ZoneInfo

from enclave.events import Kind
from enclave.jobs import JobName


@dataclass(frozen=True)
class Told:
    """An entry of the log that an email is about. Somebody could have written anything into the log,
    so a kind or a detail can also be one that nobody knows."""

    seq: int
    kind: str
    at: datetime
    details: Any

    def detail(self, name: str) -> object:
        return self.details.get(name) if isinstance(self.details, dict) else None

    def word(self, name: str) -> str:
        """This detail as a text. What is missing or broken becomes a text that fits nowhere."""
        return str(self.detail(name))


@dataclass(frozen=True)
class Moment:
    """How things are just before the email leaves. The advice depends on it."""

    # The tripwire has fired, and there is no new password yet
    must_change_password: bool
    # After the newest entry in this email
    password_changed_since: bool
    job_works_again: bool


@dataclass(frozen=True)
class Letter:
    subject: str
    text: str
    message_id: str


class Collected(StrEnum):
    """Wrong sign-ins wait and go out together. But the two kinds never wait for each other."""

    PASSWORD_WRONG = auto()
    PASSWORD_RIGHT = auto()


def collected_as(told: Told) -> Collected | None:
    """With which others this entry may share an email. None: it always has its own."""
    if told.kind != Kind.SIGN_IN_REFUSED:
        return None
    return Collected.PASSWORD_RIGHT if told.word("reason") in PASSWORD_WAS_RIGHT else Collected.PASSWORD_WRONG


def write_letter(told: Sequence[Told], moment: Moment, zone: ZoneInfo) -> Letter:
    """One email about these entries, the oldest first. More than one only if `collected_as` allows it."""
    words = _words(told, moment)
    parts = (words.what_happened, _when(told, zone), words.what_to_do, _NO_LINKS)
    return Letter(words.subject, "\n\n".join(parts) + "\n", _message_id(told))


class _Words(NamedTuple):
    subject: str
    what_happened: str
    what_to_do: str


_NO_LINKS = (
    "Enclave never puts a link into an email. An email with a link is a fake."
    " Open Enclave the way you always do."
)
# What works before there are buttons for it: features 7 and 8 must change this text
_THE_BRAKE = (
    "If not, sign everybody out at once: on the sign-in page, type your right password with a wrong code,"
    " three times. Then sign in with a right code at once, and Enclave asks for a new password."
    " If that does not work, switch Enclave off where it runs."
    " If a newer email from Enclave says something else, do what the newer one says."
)
_BAD_PASSWORDS = {
    frozenset({"wrong_password"}): "the password was wrong",
    frozenset({"wrong_email"}): "the email address was wrong",
    frozenset({"wrong_email", "wrong_password"}): "the email address or the password was wrong",
    frozenset({"setup_not_finished"}): "the setup was not finished yet",
}
_BAD_CODES = {"wrong_code": "a wrong code", "used_code": "a code from the app that was used before"}
# For these reasons a try was refused although its password was right
PASSWORD_WAS_RIGHT = frozenset(_BAD_CODES)
_BAD_RECOVERY_CODES = {
    "wrong_code": "a wrong recovery code",
    "used_code": "a recovery code that was used before",
}
_JOBS = {
    JobName.DELIVER_ALERTS: "sending alerts",
    JobName.LOOK_FOR_LEFT_JOBS: "looking for work that was left behind",
}


def _words(told: Sequence[Told], moment: Moment) -> _Words:
    newest = told[-1]
    match newest.kind:
        case Kind.AUTHENTICATOR_ADDED:
            return _Words(
                "Enclave is set up",
                "An authenticator app was connected, and the setup was finished."
                " Alerts come to this address.",
                "If that was not you, somebody else has set up this Enclave: switch it off where it runs.",
            )
        case Kind.SIGNED_IN:
            by_app = newest.word("method") == "password_totp"
            how = ", with your password and a code from your app" if by_app else ""
            return _Words(
                "New sign-in", f"Somebody signed in to your Enclave{how}.", _about_the_password(moment)
            )
        case Kind.RECOVERY_CODE_USED:
            return _Words(
                "A recovery code was used",
                "Somebody signed in to your Enclave, with your password and a recovery code."
                + _codes_left(newest),
                _about_the_password(moment)
                + "\n\nIf the sign-in was not you, that person also has your list of recovery codes.",
            )
        case Kind.SIGN_IN_REFUSED:
            right = collected_as(newest) is Collected.PASSWORD_RIGHT
            return _right_password(told, moment) if right else _wrong_password(told)
        case Kind.TRIPWIRE_FIRED:
            return _Words(
                "Somebody has your password",
                "Your right password came with a wrong code, three times in a row."
                " Enclave signed out everybody.",
                _about_the_password(moment),
            )
        case Kind.PASSWORD_CHANGED:
            return _Words(
                "Your password was changed",
                "Your password for Enclave was changed, and everybody else was signed out.",
                "If that was you, you have to do nothing."
                " If not, somebody else is in your Enclave: switch it off where it runs.",
            )
        case Kind.TEST_ALERT:
            return _Words(
                "Test alert",
                'Somebody pressed "Send test alert" in your Enclave. So the way to this mailbox works.',
                _about_the_password(moment),
            )
        case Kind.JOB_FAILED:
            return _job_failed(newest, moment)
        case _:
            return _Words(
                "Something happened",
                f"This version of Enclave does not know what it was. It is entry {newest.seq} in your log.",
                "Open Enclave and look at it.",
            )


def _wrong_password(told: Sequence[Told]) -> _Words:
    tries = len(told)
    wrong = _BAD_PASSWORDS.get(frozenset(one.word("reason") for one in told))
    what_happened = "Somebody tried to sign in to your Enclave"
    what_happened += f" {tries} times." if tries > 1 else "."
    if wrong:
        what_happened += f" Each time, {wrong}." if tries > 1 else f" {wrong.capitalize()}."
    return _Words(
        f"{tries} wrong sign-ins" if tries > 1 else "Wrong sign-in",
        what_happened,
        f"Nobody got in with that. {'You have to do nothing.' if wrong else 'More about it is in your log.'}",
    )


def _right_password(told: Sequence[Told], moment: Moment) -> _Words:
    tries = len(told)
    codes = {_code_in_words(one) for one in told}
    code = codes.pop() if len(codes) == 1 else "a code that was wrong or used before"
    how_often = f" {tries} times, but each time" if tries > 1 else ", but"
    return _Words(
        f"Your right password, {f'{tries} times ' if tries > 1 else ''}with a wrong code",
        f"Somebody typed your right password{how_often} {code}. Nobody got in with that.",
        _about_the_password(moment),
    )


def _code_in_words(told: Told) -> str:
    codes = _BAD_RECOVERY_CODES if told.word("method") == "recovery_code" else _BAD_CODES
    return codes[told.word("reason")]


def _codes_left(told: Told) -> str:
    match told.detail("codes_left"):
        case 0:
            return " After that, no code was left."
        case 1:
            return " After that, 1 code was left."
        case int(left):
            return f" After that, {left} codes were left."
        case _:
            return ""


def _job_failed(told: Told, moment: Moment) -> _Words:
    job = told.word("job")
    name = f": {_JOBS[JobName(job)]}" if job in _JOBS else ""
    if job == JobName.DELIVER_ALERTS:
        what_to_do = "It works again, because this email has arrived. Your log shows which alerts still wait."
    elif moment.job_works_again:
        what_to_do = "It works again. You have to do nothing."
    else:
        what_to_do = "When this email left, it still did not work. Look if all parts of Enclave run."
    return _Words(
        "A job did not work",
        f"Enclave tried a job at least twice, and it failed each time{name}.",
        what_to_do,
    )


def _about_the_password(moment: Moment) -> str:
    """What to do when somebody else may know the password. The first one that fits the moment counts."""
    if moment.must_change_password:
        # Now the brake does nothing, and who types three wrong codes first could be too late
        return (
            "Enclave waits for a new password, and who signs in first chooses it."
            " So sign in now, and choose it yourself."
            " If you can't get in any more, switch Enclave off where it runs."
        )
    if moment.password_changed_since:
        # Now the brake would only fire the tripwire once more
        return (
            "Your password was changed after that. If you changed it, you have to do nothing."
            " If not, somebody else is in your Enclave: switch Enclave off where it runs."
        )
    return f"If that was you, you have to do nothing.\n\n{_THE_BRAKE}"


def _when(told: Sequence[Told], zone: ZoneInfo) -> str:
    first, last = _time(told[0].at, zone), _time(told[-1].at, zone)
    return f"First: {first}\nLast: {last}" if len(told) > 1 else f"When: {first}"


def _time(at: datetime, zone: ZoneInfo) -> str:
    local = at.astimezone(zone)
    return f"{local:%A}, {local.day} {local:%B %Y, %H:%M:%S} ({zone.key})"


def _message_id(told: Sequence[Told]) -> str:
    """The same for the same entries. So a mail program can see that an email has come twice.

    The numbers alone are not enough: another Enclave counts from 1 too.
    """
    microseconds = (told[-1].at - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(microseconds=1)
    return f"<{told[0].seq}-{told[-1].seq}-{microseconds}@enclave.invalid>"
