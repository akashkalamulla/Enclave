import base64

import pytest

from enclave.auth.totp import accepted_step, new_key, setup_address

# The examples of RFC 6238, the standard of these codes. Every authenticator app gives the same ones
KEY = base64.b32encode(b"12345678901234567890").decode()
SECOND_59 = (59, 1, "287082")
WITH_A_ZERO_IN_FRONT = (1111111109, 37037036, "081804")


def test_a_new_key_is_long_and_different_each_time() -> None:
    one, two = new_key(), new_key()
    assert one != two
    assert len(base64.b32decode(one)) == 20


def test_the_address_for_the_qr_code_names_enclave_and_the_email() -> None:
    assert setup_address(KEY, "test@example.com") == (
        f"otpauth://totp/Enclave:test%40example.com?secret={KEY}&issuer=Enclave"
    )


@pytest.mark.parametrize(("now", "step", "code"), [SECOND_59, WITH_A_ZERO_IN_FRONT])
def test_the_code_of_this_moment_gives_the_number_of_its_step(now: int, step: int, code: str) -> None:
    assert accepted_step(KEY, code, now, last_step=None) == step


def test_the_code_of_the_last_and_of_the_next_30_seconds_is_good_too() -> None:
    now, step, code = WITH_A_ZERO_IN_FRONT
    assert accepted_step(KEY, code, now + 30, last_step=None) == step
    assert accepted_step(KEY, code, now - 30, last_step=None) == step


def test_a_code_from_two_steps_away_is_refused() -> None:
    now, _, code = WITH_A_ZERO_IN_FRONT
    assert accepted_step(KEY, code, now + 60, last_step=None) is None
    assert accepted_step(KEY, code, now - 60, last_step=None) is None


def test_a_step_begins_and_ends_on_the_second() -> None:
    # This step is the 30 seconds from 1111111080 on. One step more on both sides makes 90 seconds
    _, step, code = WITH_A_ZERO_IN_FRONT
    first = 1111111080 - 30
    assert accepted_step(KEY, code, first - 0.1, last_step=None) is None
    assert accepted_step(KEY, code, first, last_step=None) == step
    assert accepted_step(KEY, code, first + 89.9, last_step=None) == step
    assert accepted_step(KEY, code, first + 90, last_step=None) is None


def test_the_same_code_never_works_twice() -> None:
    now, step, code = WITH_A_ZERO_IN_FRONT
    assert accepted_step(KEY, code, now, last_step=step) is None
    assert accepted_step(KEY, code, now + 30, last_step=step) is None


def test_a_code_that_is_older_than_the_last_used_one_is_refused() -> None:
    now, step, code = WITH_A_ZERO_IN_FRONT
    assert accepted_step(KEY, code, now, last_step=step + 1) is None


def test_the_code_after_the_last_used_one_is_good() -> None:
    now, step, code = WITH_A_ZERO_IN_FRONT
    assert accepted_step(KEY, code, now, last_step=step - 1) == step


@pytest.mark.parametrize("wrong", ["081805", "000000", "81804", "0081804", ""])
def test_a_wrong_code_is_refused(wrong: str) -> None:
    now, _, _ = WITH_A_ZERO_IN_FRONT
    assert accepted_step(KEY, wrong, now, last_step=None) is None


def test_the_code_of_another_key_is_refused() -> None:
    now, _, code = WITH_A_ZERO_IN_FRONT
    assert accepted_step(new_key(), code, now, last_step=None) is None
