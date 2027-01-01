import base64
from json import loads
from pathlib import Path

import pytest
from pydantic import SecretStr

from enclave.server_key import CannotOpen, ServerKey

EXAMPLE = loads((Path(__file__).parents[1] / "examples" / "server_key_format_1.json").read_text())


def key_of(raw: bytes) -> ServerKey:
    return ServerKey(SecretStr(base64.b64encode(raw).decode()))


KEY = key_of(bytes(32))


def test_what_is_locked_can_be_opened() -> None:
    sealed = KEY.seal(b"the secret of the app", "totp")
    assert KEY.unseal(sealed, "totp") == b"the secret of the app"
    assert b"the secret" not in sealed


def test_the_same_secret_looks_different_each_time() -> None:
    one, two = KEY.seal(b"same", "totp"), KEY.seal(b"same", "totp")
    assert one != two
    # The same number used twice with one key would break the lock: the start of both halves must differ
    assert one[1:13] != two[1:13] and one[61:73] != two[61:73]


def test_the_format_number_is_in_front() -> None:
    assert KEY.seal(b"secret", "totp")[0] == 1


def test_one_changed_byte_anywhere_is_refused() -> None:
    sealed = KEY.seal(b"secret", "totp")
    for place in range(len(sealed)):
        changed = bytearray(sealed)
        changed[place] ^= 1
        with pytest.raises(CannotOpen):
            KEY.unseal(bytes(changed), "totp")


def test_a_part_that_is_cut_off_is_refused() -> None:
    sealed = KEY.seal(b"secret", "totp")
    for length in range(len(sealed)):
        with pytest.raises(CannotOpen):
            KEY.unseal(sealed[:length], "totp")


def test_another_purpose_is_refused() -> None:
    with pytest.raises(CannotOpen):
        KEY.unseal(KEY.seal(b"secret", "totp"), "storage account")


def test_another_key_is_refused() -> None:
    with pytest.raises(CannotOpen):
        key_of(b"x" * 32).unseal(KEY.seal(b"secret", "totp"), "totp")


def test_an_old_secret_in_format_1_stays_readable() -> None:
    key = ServerKey(SecretStr(EXAMPLE["server_master_key"]))
    opened = key.unseal(bytes.fromhex(EXAMPLE["sealed_hex"]), EXAMPLE["purpose"])
    assert opened == EXAMPLE["secret"].encode()


@pytest.mark.parametrize("raw", [b"", b"x" * 31, b"x" * 33])
def test_a_key_of_another_length_is_none(raw: bytes) -> None:
    with pytest.raises(ValueError, match="32 bytes"):
        key_of(raw)


def test_a_key_that_is_no_base64_is_none_and_its_text_is_not_shown() -> None:
    with pytest.raises(ValueError, match="32 bytes") as error:
        ServerKey(SecretStr("geheim!" * 6 + "ge"))
    assert "geheim" not in str(error.value)
    # An earlier error would be printed too, and it could hold the text
    assert error.value.__context__ is None


def test_the_key_is_not_shown_by_accident() -> None:
    assert base64.b64encode(b"x" * 32).decode() not in repr(key_of(b"x" * 32))
    assert "xxx" not in repr(vars(key_of(b"x" * 32)))
