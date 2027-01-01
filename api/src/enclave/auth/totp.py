"""The code with six digits from the authenticator app (TOTP, RFC 6238).

The app and the server know the same key, and both look at the clock. So both calculate the same code.
"""

import hmac

import pyotp

# The purpose with which the server locks the key of the app
KEY_PURPOSE = "totp"

# How long one code is shown, in seconds
STEP_SECONDS = 30

# A number that is older than every step
NO_STEP = -1


def new_key() -> str:
    """A key for a new authenticator app, as text that somebody can also type into the app."""
    return pyotp.random_base32()


def setup_address(key: str, email: str) -> str:
    """What the QR code holds. The app shows the email, so the owner knows which account it is."""
    return pyotp.TOTP(key).provisioning_uri(name=email, issuer_name="Enclave")


def accepted_step(key: str, code: str, now: float, last_step: int | None) -> int | None:
    """The number of the step that this code belongs to, or None if the code is refused.

    `now` is the clock in seconds since 1970. A step is 30 seconds long. Good are the code of this step,
    of the one before and of the one after, because two clocks are never exactly the same.
    `last_step` is the step of the last code that was used, or None if there was none. A code of that step
    or of an older one is refused, so nobody can use a code again that they have seen.
    """
    step_now = int(now) // STEP_SECONDS
    for step in (step_now - 1, step_now, step_now + 1):
        if last_step is not None and step <= last_step:
            continue
        if hmac.compare_digest(_code_of(key, step), code):
            return step
    return None


def _code_of(key: str, step: int) -> str:
    """The six digits that every authenticator app with this key shows in this step."""
    return pyotp.HOTP(key).at(step)
