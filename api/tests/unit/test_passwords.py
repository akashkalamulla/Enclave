import asyncio
import threading
import time
import unicodedata
from collections.abc import Iterator

import argon2
import pytest
from pydantic import SecretStr

from enclave.auth.passwords import Passwords, Place
from enclave.errors import Busy

PASSWORD = SecretStr("only a test password")
# Two at work and twenty who wait
PLACES = 22


@pytest.fixture
def passwords() -> Iterator[Passwords]:
    passwords = Passwords()
    yield passwords
    passwords.close()


@pytest.fixture
def place(passwords: Passwords) -> Place:
    return passwords.take_place()


async def all_have_started() -> None:
    """Every task that is made before this has run up to its first wait."""
    await asyncio.sleep(0)


def free_places(passwords: Passwords) -> int:
    """It takes all that are free, and gives them back."""
    taken: list[Place] = []
    try:
        while True:
            taken.append(passwords.take_place())
    except Busy:
        return len(taken)
    finally:
        for place in taken:
            place.leave()


async def test_the_right_password_fits_and_a_wrong_one_does_not(place: Place) -> None:
    hashed = await place.hash(PASSWORD)
    assert await place.fits(PASSWORD, hashed)
    assert not await place.fits(SecretStr("Only a test password"), hashed)
    assert not await place.fits(SecretStr(""), hashed)


async def test_the_hash_says_how_slow_it_is_and_never_the_password(place: Place) -> None:
    one, two = await place.hash(PASSWORD), await place.hash(PASSWORD)
    # 64 MiB of memory, 3 passes, 4 lanes: docs/spec/02-security-model.md
    assert one.startswith("$argon2id$v=19$m=65536,t=3,p=4$")
    assert PASSWORD.get_secret_value() not in one
    assert one != two


async def test_the_same_letter_from_a_mac_and_from_windows_is_the_same_password(place: Place) -> None:
    in_one_part, in_two_parts = (unicodedata.normalize(form, "café au lait") for form in ("NFC", "NFD"))
    assert in_one_part != in_two_parts
    assert await place.fits(SecretStr(in_two_parts), await place.hash(SecretStr(in_one_part)))


async def test_a_hash_like_another_one_is_equal_only_for_the_same_text(place: Place) -> None:
    first = await place.hash(SecretStr("7Q4K9ZXC"))
    assert await place.hash_like(SecretStr("7Q4K9ZXC"), first) == first
    other = await place.hash_like(SecretStr("7Q4K9ZXD"), first)
    assert other != first
    # The same strength and the same salt, and it is a real hash
    assert other.split("$")[:5] == first.split("$")[:5]
    assert await place.fits(SecretStr("7Q4K9ZXD"), other)


async def test_a_hash_like_an_older_and_weaker_one_has_its_strength(place: Place) -> None:
    weak = argon2.PasswordHasher(time_cost=1, memory_cost=1024, parallelism=1).hash("7Q4K9ZXC")
    assert await place.hash_like(SecretStr("7Q4K9ZXC"), weak) == weak


async def test_the_server_goes_on_while_passwords_are_calculated(passwords: Passwords) -> None:
    ten = [asyncio.create_task(passwords.take_place().hash(PASSWORD)) for _ in range(10)]
    await all_have_started()
    # If one of them had held up the server, it would be ready before this line
    assert not any(task.done() for task in ten)
    await asyncio.gather(*ten)


async def test_never_more_than_two_at_the_same_time(
    passwords: Passwords, monkeypatch: pytest.MonkeyPatch
) -> None:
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
    await asyncio.gather(*(passwords.take_place().hash(PASSWORD) for _ in range(12)))
    assert most == 2


# The line


async def test_number_23_is_sent_away_at_once_and_later_it_works_again(passwords: Passwords) -> None:
    places = [passwords.take_place() for _ in range(PLACES)]
    with pytest.raises(Busy):
        passwords.take_place()
    places[7].leave()
    assert await passwords.take_place().hash(PASSWORD)
    with pytest.raises(Busy):
        passwords.take_place()


async def test_one_place_is_enough_for_all_calculations_of_one_request(passwords: Passwords) -> None:
    """Otherwise somebody else could take it between two of them, and the request would end in the middle."""
    with passwords.take_place() as place:
        assert free_places(passwords) == PLACES - 1
        first = await place.hash(PASSWORD)
        others = [passwords.take_place() for _ in range(PLACES - 1)]
        with pytest.raises(Busy):
            passwords.take_place()
        assert [await place.hash_like(PASSWORD, first) for _ in range(9)] == [first] * 9
    assert len(others) == PLACES - 1 and free_places(passwords) == 1


async def test_an_error_gives_the_place_back(passwords: Passwords) -> None:
    with pytest.raises(argon2.exceptions.InvalidHashError), passwords.take_place() as place:
        await place.fits(PASSWORD, "no hash at all")
    assert free_places(passwords) == PLACES


async def test_a_browser_that_goes_away_gives_the_place_back(passwords: Passwords) -> None:
    async def request() -> None:
        with passwords.take_place() as place:
            await place.hash(PASSWORD)

    requests = [asyncio.create_task(request()) for _ in range(PLACES)]
    await all_have_started()
    assert free_places(passwords) == 0
    for one in requests:
        one.cancel()
    await asyncio.wait(requests)
    assert free_places(passwords) == PLACES


async def test_who_leaves_twice_gives_only_one_place_back(passwords: Passwords) -> None:
    places = [passwords.take_place() for _ in range(PLACES)]
    for _ in range(2):
        places[0].leave()
    assert free_places(passwords) == 1


async def test_who_has_left_can_not_calculate_any_more(passwords: Passwords) -> None:
    with passwords.take_place() as place:
        pass
    with pytest.raises(RuntimeError):
        await place.hash(PASSWORD)


async def test_after_the_end_no_thread_is_left() -> None:
    before = set(threading.enumerate())
    passwords = Passwords()
    await passwords.take_place().hash(PASSWORD)
    own = set(threading.enumerate()) - before
    assert own
    passwords.close()
    assert not own & set(threading.enumerate())
