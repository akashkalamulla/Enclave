"""What the emails say (D38, D39). It knows no database and no mail server, so a test can read every email.

Each text keeps to these rules:
- What happened stands in the past, because an email can be late. What to do fits the moment when it leaves.
- No password, no code, no email address, no file name.
- From the log come only numbers, and the address where somebody came from. Never words.
- Nothing that turns into a link. So the owner knows that an email with a link is a fake.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum, auto
from typing import Any, NamedTuple
from zoneinfo import ZoneInfo

from enclave.auth.limits import PLACES
from enclave.events import Kind
from enclave.ip import THIS_PC, counted_ip
from enclave.jobs import JobName


@dataclass(frozen=True)
class Told:
    """An entry of the log that an email is about. Somebody could have written anything into the log,
    so a kind, an address or a detail can also be one that nobody knows."""

    seq: int
    kind: str
    at: datetime
    ip: str | None
    details: Any

    def detail(self, name: str) -> object:
        return self.details.get(name) if isinstance(self.details, dict) else None

    def word(self, name: str) -> str:
        """This detail as a text. What is missing or broken becomes a text that fits nowhere."""
        return str(self.detail(name))

    def number(self, name: str) -> int | None:
        """This detail, if it is a number that counts something."""
        value = self.detail(name)
        return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


@dataclass(frozen=True)
class Moment:
    """How things are just before the email leaves. The advice depends on it."""

    # The tripwire has fired, and there is no new password yet
    must_change_password: bool
    # After the newest entry in this email
    password_changed_since: bool
    job_works_again: bool
    # Until then, codes from the app are refused, also the right ones. None: they are not
    app_codes_closed_until: datetime | None


@dataclass(frozen=True)
class Letter:
    subject: str
    text: str
    message_id: str


class Collected(StrEnum):
    """Tries that wait and go out together. But one group never waits for another."""

    # With a wrong code. Nothing else may hold this up
    RIGHT_PASSWORD = auto()
    # Also with the right password, while codes from the app are refused
    OTHER_SIGN_INS = auto()
    LOCKS = auto()


# Everything else always has an email of its own
COLLECTED_KINDS = frozenset({Kind.SIGN_IN_REFUSED, Kind.ADDRESS_LOCKED, Kind.ADDRESS_BLOCKED})


def collected_as(told: Told) -> Collected | None:
    """With which others this entry may share an email. None: it always has its own."""
    if told.kind not in COLLECTED_KINDS:
        return None
    if told.word("reason") in ONLY_THE_CODE_WAS_WRONG:
        return Collected.RIGHT_PASSWORD
    return Collected.OTHER_SIGN_INS if told.kind == Kind.SIGN_IN_REFUSED else Collected.LOCKS


def write_letter(told: Sequence[Told], moment: Moment, zone: ZoneInfo) -> Letter:
    """One email about these entries, the oldest first. More than one only if `collected_as` allows it."""
    words = _words(told, moment, zone)
    parts = (words.what_happened, _when(told, zone) + _from(told), words.what_to_do, _NO_LINKS)
    return Letter(words.subject, "\n\n".join(parts) + "\n", _message_id(told))


class _Words(NamedTuple):
    subject: str
    what_happened: str
    what_to_do: str


_NO_LINKS = (
    "Enclave never puts a link into an email. An email with a link is a fake."
    " Open Enclave the way you always do."
)
_NOBODY_GOT_IN = "Nobody got in with that."
# Five tries are fast gone: two typing mistakes, and then the three wrong codes of the brake
_IF_LOCKED = "If the page says that this device is locked, take another one, or wait until the time is over."
# What works before there are buttons for it: features 7 and 8 must change this text
_THE_BRAKE = (
    "If not, sign everybody out at once: on the sign-in page, type your right password with a wrong code,"
    " three times. Then sign in with {code} at once, and Enclave asks for a new password.{again}"
    f" {_IF_LOCKED}"
    " If that does not work, switch Enclave off where it runs."
    " If a newer email from Enclave says something else, do what the newer one says."
)
_ABOUT_A_LOCK = (
    "Nobody got in with that, and you can still sign in from every other address."
    " If that was you, wait until the time is over, or take another device. If not, you have to do nothing."
)
_BAD_PASSWORDS = {
    frozenset({"wrong_password"}): "the password was wrong",
    frozenset({"wrong_email"}): "the email address was wrong",
    frozenset({"wrong_email", "wrong_password"}): "the email address or the password was wrong",
    frozenset({"setup_not_finished"}): "the setup was not finished yet",
}
_BAD_CODES = {"wrong_code": "a wrong code", "used_code": "a code from the app that was used before"}
# For these reasons a try was refused although its password was right
ONLY_THE_CODE_WAS_WRONG = frozenset(_BAD_CODES)
_BAD_RECOVERY_CODES = {
    "wrong_code": "a wrong recovery code",
    "used_code": "a recovery code that was used before",
}
# The password was right too. But codes from the app were refused, so nobody looked at the code
_CODE_NOT_LOOKED_AT = "app_codes_closed"
_LOCKED_FOR = {"15": " for 15 minutes", "60": " for 1 hour", "1440": " for 24 hours"}
_JOBS = {
    JobName.DELIVER_ALERTS: "sending alerts",
    JobName.LOOK_FOR_LEFT_JOBS: "looking for work that was left behind",
    JobName.WRITE_JOINT_ENTRY: "writing the entry about very many addresses",
    JobName.DELETE_OLD_ROWS: "deleting old tries and old sessions",
}


def _words(told: Sequence[Told], moment: Moment, zone: ZoneInfo) -> _Words:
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
                "New sign-in",
                f"Somebody signed in to your Enclave{how}.",
                _about_the_password(moment, zone),
            )
        case Kind.RECOVERY_CODE_USED:
            return _Words(
                "A recovery code was used",
                "Somebody signed in to your Enclave, with your password and a recovery code."
                + _codes_left(newest),
                _about_the_password(moment, zone)
                + "\n\nIf the sign-in was not you, that person also has your list of recovery codes.",
            )
        case Kind.SIGN_IN_REFUSED | Kind.ADDRESS_LOCKED | Kind.ADDRESS_BLOCKED:
            right = collected_as(newest) is Collected.RIGHT_PASSWORD
            return (_right_password if right else _other_tries)(told, moment, zone)
        case Kind.TRIPWIRE_FIRED:
            return _Words(
                "Somebody has your password",
                "Your right password came with a wrong code, for the third time in a row."
                f" Enclave signed out everybody.{_locked_too(told)}",
                _about_the_password(moment, zone),
            )
        case Kind.APP_CODES_CLOSED:
            return _Words(
                f"Codes from your app {_are_refused(moment)}",
                "Your right password came with a wrong code, for the tenth time in 24 hours."
                f"{_locked_too(told)} {_NOBODY_GOT_IN}",
                _about_refused_codes(moment, zone),
            )
        case Kind.MANY_ADDRESSES:
            return _Words(
                "Very many addresses tried to sign in",
                f"More than {PLACES} addresses tried to sign in to your Enclave in 24 hours."
                + _how_many(newest),
                f"{_NOBODY_GOT_IN} You have to do nothing."
                " As long as it goes on, your log gets one entry an hour for all of them together.",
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
                _about_the_password(moment, zone),
            )
        case Kind.JOB_FAILED:
            return _job_failed(newest, moment)
        case _:
            return _Words(
                "Something happened",
                f"This version of Enclave does not know what it was. It is entry {newest.seq} in your log.",
                "Open Enclave and look at it.",
            )


# Wrong sign-ins and locks


def _right_password(told: Sequence[Told], moment: Moment, zone: ZoneInfo) -> _Words:
    """Only the code was wrong."""
    tries = len(told)
    codes = {_code_in_words(one) for one in told}
    code = codes.pop() if len(codes) == 1 else "a code that was wrong or used before"
    how_often = f" {tries} times, but each time" if tries > 1 else ", but"
    return _Words(
        f"Your right password, {f'{tries} times ' if tries > 1 else ''}with a wrong code",
        f"Somebody typed your right password{how_often} {code}.{_locked_too(told)} {_NOBODY_GOT_IN}",
        _about_the_password(moment, zone),
    )


def _other_tries(told: Sequence[Told], moment: Moment, zone: ZoneInfo) -> _Words:
    """Wrong passwords and locks. And also right passwords, while codes from the app were refused.

    That can be the owner with a right code. So then the email says it, whatever else is in it.
    """
    words = _locks(told) if collected_as(told[-1]) is Collected.LOCKS else _wrong_sign_ins(told)
    right = _right_ones(told)
    if not right:
        return words
    if right == sum(one.kind != Kind.ADDRESS_BLOCKED for one in told):
        how_often = f" {right} times" if right > 1 else ""
        subject = f"Your right password{how_often}, but codes from the app {_are_refused(moment)}"
    else:
        subject = f"{words.subject}, {right} of them with your right password"
    return _Words(subject, f"{words.what_happened} {_NOBODY_GOT_IN}", _about_refused_codes(moment, zone))


def _wrong_sign_ins(told: Sequence[Told]) -> _Words:
    tries, right = len(told), _right_ones(told)
    wrong = _BAD_PASSWORDS.get(frozenset(one.word("reason") for one in told) - {_CODE_NOT_LOOKED_AT})
    what_happened = f"Somebody tried to sign in to your Enclave{f' {tries} times' if tries > 1 else ''}."
    if wrong:
        what_happened += _how_often(tries - right, tries, wrong)
    return _Words(
        f"{tries} wrong sign-ins" if tries > 1 else "Wrong sign-in",
        what_happened + _right_ones_in_words(right, tries),
        f"{_NOBODY_GOT_IN} {'You have to do nothing.' if wrong else 'More about it is in your log.'}",
    )


def _locks(told: Sequence[Told]) -> _Words:
    """New locks, and addresses that tried again while they were locked."""
    locks = sum(one.kind == Kind.ADDRESS_LOCKED for one in told)
    again = len(told) - locks
    if len(told) == locks == 1:
        what_happened = _wrong_sign_ins(told).what_happened + _locked_too(told)
        return _Words("An address was locked", what_happened, _ABOUT_A_LOCK)
    what_happened = ""
    if locks:
        subject = f"Addresses were locked {locks} times" if locks > 1 else "An address was locked"
        what_happened = (
            f"{subject},{' each time' if locks > 1 else ''} after the fifth wrong try from there."
            + _right_ones_in_words(_right_ones(told), locks)
        )
    else:
        subject = f"{again} locked addresses tried again" if again > 1 else "A locked address tried again"
    if again:
        who, they_were = (f"{again} addresses", "they were") if again > 1 else ("An address", "it was")
        what_happened += (
            f" {who} tried to sign in to your Enclave again, while {they_were} locked."
            " Enclave did not even look at that."
        )
    return _Words(subject, what_happened.strip(), _ABOUT_A_LOCK)


def _right_ones(told: Sequence[Told]) -> int:
    """How many had the right password, and nobody looked at the code?"""
    return sum(one.word("reason") == _CODE_NOT_LOOKED_AT for one in told)


def _right_ones_in_words(right: int, tries: int) -> str:
    if not right:
        return ""
    codes, them, were = ("codes", "them", "were") if right > 1 else ("code", "it", "was")
    return (
        _how_often(right, tries, "the password was right")
        + f" Enclave refused the {codes} without looking at {them},"
        + f" so nobody knows if the {codes} {were} right."
    )


def _locked_too(told: Sequence[Told]) -> str:
    """For an email about something else: what a try did to its address. Mostly nothing."""
    locks = sum(one.detail("locked_minutes") is not None for one in told)
    if not locks:
        return ""
    if len(told) == 1:
        how_long = _LOCKED_FOR.get(told[0].word("locked_minutes"), "")
        return f" It was the fifth try from the same address, so this address was locked{how_long}."
    return _how_often(locks, len(told), "the address was locked after that")


def _how_often(times: int, tries: int, what: str) -> str:
    """One sentence: this is true for so many of these tries."""
    if tries == 1:
        return f" {what.capitalize()}."
    how_often = "Each time" if times == tries else f"{times} time{'s' if times > 1 else ''}"
    return f" {how_often}, {what}."


def _code_in_words(told: Told) -> str:
    codes = _BAD_RECOVERY_CODES if told.word("method") == "recovery_code" else _BAD_CODES
    return codes[told.word("reason")]


# The numbers of some other kinds


def _codes_left(told: Told) -> str:
    match told.number("codes_left"):
        case None:
            return ""
        case 0:
            return " After that, no code was left."
        case 1:
            return " After that, 1 code was left."
        case left:
            return f" After that, {left:,} codes were left."


def _how_many(told: Told) -> str:
    addresses, tries = told.number("addresses"), told.number("tries")
    if addresses is None or tries is None:
        return ""
    return f" This email is about {addresses:,} of them, with {tries:,} {'try' if tries == 1 else 'tries'}."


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


# What to do


def _about_the_password(moment: Moment, zone: ZoneInfo) -> str:
    """What to do when somebody else may know the password. The first one that fits the moment counts."""
    if moment.password_changed_since and not moment.must_change_password:
        # Now the brake would only fire the tripwire once more
        return (
            "Your password was changed after that. If you changed it, you have to do nothing."
            " If not, somebody else is in your Enclave: switch Enclave off where it runs."
        )
    refused, now_with, code, again = "", "now", "a right code", ""
    if moment.app_codes_closed_until:
        refused = (
            "After ten wrong codes, Enclave refuses every code from the app"
            f" until {_time(moment.app_codes_closed_until, zone)}, also the right ones."
            " If you want to sign in before that, a recovery code works.\n\n"
        )
        now_with, code = "now with a recovery code", "a recovery code"
        again = " With the new password, codes from the app work again."
    if moment.must_change_password:
        # Now the brake does nothing, and who types three wrong codes first could be too late
        return (
            f"{refused}Enclave waits for a new password, and who signs in first chooses it."
            f" So sign in {now_with}, and choose it yourself.{again} {_IF_LOCKED}"
            " If you can't get in any more, switch Enclave off where it runs."
        )
    return f"{refused}If that was you, you have to do nothing.\n\n{_THE_BRAKE.format(code=code, again=again)}"


def _about_refused_codes(moment: Moment, zone: ZoneInfo) -> str:
    """The same, for an email about the time when codes from the app were refused. That can be over."""
    over = (
        "After ten wrong codes, Enclave refused every code from the app, also the right ones."
        " Now they work again.\n\n"
    )
    return ("" if moment.app_codes_closed_until else over) + _about_the_password(moment, zone)


def _are_refused(moment: Moment) -> str:
    return "are refused" if moment.app_codes_closed_until else "were refused"


# When, from where, and the number of the email


def _when(told: Sequence[Told], zone: ZoneInfo) -> str:
    first, last = _time(told[0].at, zone), _time(told[-1].at, zone)
    return f"First: {first}\nLast: {last}" if len(told) > 1 else f"When: {first}"


def _time(at: datetime, zone: ZoneInfo) -> str:
    local = at.astimezone(zone)
    return f"{local:%A}, {local.day} {local:%B %Y, %H:%M:%S} ({zone.key})"


def _from(told: Sequence[Told]) -> str:
    """The line about the address. Nothing when somebody came from nowhere, or from before feature 6.

    Who changed the log could have written a link there. So each address is read once more. And its dots
    stand in brackets, because some mail programs make a link out of every address.
    """
    addresses = {counted_ip(one.ip or "") or "" for one in told}
    if "" in addresses:
        return ""
    if len(addresses) > 1:
        return f"\nFrom: {len(addresses)} addresses"
    address = addresses.pop()
    return f"\nFrom: {'the PC where Enclave runs' if address == THIS_PC else address.replace('.', '[.]')}"


def _message_id(told: Sequence[Told]) -> str:
    """The same for the same entries. So a mail program can see that an email has come twice.

    The numbers alone are not enough: another Enclave counts from 1 too.
    """
    microseconds = (told[-1].at - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(microseconds=1)
    return f"<{told[0].seq}-{told[-1].seq}-{microseconds}@enclave.invalid>"
