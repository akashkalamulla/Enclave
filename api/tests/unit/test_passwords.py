import asyncio
import threading
import time
import unicodedata

import argon2
import pytest
from pydantic import SecretStr

from enclave.auth.passwords import Passwords
from enclave.errors import Busy

PASSWORD = SecretStr("only a test password")


async def all_have_started() -> None:
    """Every task that is made before this has run up to its first wait."""
    await asyncio.sleep(0)


async def test_the_right_password_fits_and_a_wrong_one_does_not() -> None:
    passwords = Passwords()
    hashed = await passwords.hash(PASSWORD)
    assert await passwords.fits(PASSWORD, hashed)
    assert not await passwords.fits(SecretStr("Only a test password"), hashed)
    assert not await passwords.fits(SecretStr(""), hashed)


async def test_the_hash_says_how_slow_it_is_and_never_the_password() -> None:
    passwords = Passwords()
    one, two = await passwords.hash(PASSWORD), await passwords.hash(PASSWORD)
    # 64 MiB of memory, 3 passes, 4 lanes: docs/spec/02-security-model.md
    assert one.startswith("$argon2id$v=19$m=65536,t=3,p=4$")
    assert PASSWORD.get_secret_value() not in one
    assert one != two


async def test_the_same_letter_from_a_mac_and_from_windows_is_the_same_password() -> None:
    passwords = Passwords()
    in_one_part, in_two_parts = (unicodedata.normalize(form, "café au lait") for form in ("NFC", "NFD"))
    assert in_one_part != in_two_parts
    assert await passwords.fits(SecretStr(in_two_parts), await passwords.hash(SecretStr(in_one_part)))


async def test_a_hash_like_another_one_is_equal_only_for_the_same_text() -> None:
    passwords = Passwords()
    first = await passwords.hash(SecretStr("7Q4K9ZXC"))
    assert await passwords.hash_like(SecretStr("7Q4K9ZXC"), first) == first
    other = await passwords.hash_like(SecretStr("7Q4K9ZXD"), first)
    assert other != first
    # The same strength and the same salt, and it is a real hash
    assert other.split("$")[:5] == first.split("$")[:5]
    assert await passwords.fits(SecretStr("7Q4K9ZXD"), other)


async def test_a_hash_like_an_older_and_weaker_one_has_its_strength() -> None:
    weak = argon2.PasswordHasher(time_cost=1, memory_cost=1024, parallelism=1).hash("7Q4K9ZXC")
    assert await Passwords().hash_like(SecretStr("7Q4K9ZXC"), weak) == weak


async def test_the_server_goes_on_while_passwords_are_calculated() -> None:
    passwords = Passwords()
    ten = [asyncio.create_task(passwords.hash(PASSWORD)) for _ in range(10)]
    await all_have_started()
    # If one of them had held up the server, it would be ready before this line
    assert not any(task.done() for task in ten)
    await asyncio.gather(*ten)


async def test_never_more_than_two_at_the_same_time(monkeypatch: pytest.MonkeyPatch) -> None:
    counting = threading.Lock()
    now = most = 0

    def slow(self: argon2.PasswordHasher, text: str, *, salt: bytes | None = None) -> str:
        nonlocal now, most
        with counting:
            now += 1
            most = max(most, now)
        time.sleep(0.01)
        with counting:
            now -= 1
        return "a hash"

    monkeypatch.setattr(argon2.PasswordHasher, "hash", slow)
    passwords = Passwords()
    await asyncio.gather(*(passwords.hash(PASSWORD) for _ in range(12)))
    assert most == 2


async def test_number_23_is_sent_away_at_once_and_later_it_works_again() -> None:
    passwords = Passwords()
    at_work_and_in_line = [asyncio.create_task(passwords.hash(PASSWORD)) for _ in range(2 + 20)]
    await all_have_started()
    with pytest.raises(Busy):
        await passwords.hash(PASSWORD)
    with pytest.raises(Busy):
        await passwords.fits(PASSWORD, "never looked at")
    assert len(await asyncio.gather(*at_work_and_in_line)) == 22
    assert await passwords.hash(PASSWORD)


async def test_an_error_gives_the_place_in_the_line_back() -> None:
    passwords = Passwords()
    for _ in range(30):
        with pytest.raises(argon2.exceptions.InvalidHashError):
            await passwords.fits(PASSWORD, "no hash at all")


async def test_after_the_end_no_thread_is_left() -> None:
    before = set(threading.enumerate())
    passwords = Passwords()
    await passwords.hash(PASSWORD)
    own = set(threading.enumerate()) - before
    assert own
    passwords.close()
    assert not own & set(threading.enumerate())
