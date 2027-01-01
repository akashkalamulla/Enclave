import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from enclave.chain import START, Entry, Link, first_broken, hash_of, next_entry

EXAMPLES = json.loads((Path(__file__).parents[1] / "examples/audit_format_1.json").read_text("utf-8"))
NOON = datetime(2027, 1, 1, 12, tzinfo=UTC)


def example(number: int) -> Entry:
    fields: dict[str, Any] = dict(EXAMPLES["entries"][number - 1])
    fields["at"] = datetime.fromisoformat(fields["at"])
    for name in ("prev_hash", "hash"):
        fields[name] = bytes.fromhex(fields[name])
    return Entry(**fields)


def chain(length: int, after: Link = START) -> list[Entry]:
    """Good entries, one after the other."""
    entries: list[Entry] = []
    for number in range(length):
        at = NOON + timedelta(seconds=number)
        entries.append(
            next_entry(after, at=at, kind="signed_in", actor="owner", result="ok", details={"n": number})
        )
        after = entries[-1].link
    return entries


# The hash


@pytest.mark.parametrize("number", [1, 2])
def test_the_fixed_examples_still_fit(number: int) -> None:
    assert hash_of(example(number)) == example(number).hash


def test_a_new_entry_is_like_the_example() -> None:
    old = example(2)
    assert old == next_entry(
        example(1).link,
        at=old.at,
        kind=old.kind,
        actor=old.actor,
        result=old.result,
        device=old.device,
        ip=old.ip,
        country=old.country,
        details=old.details,
    )


@pytest.mark.parametrize(
    "change",
    [
        {"seq": 3},
        {"at": example(2).at + timedelta(microseconds=1)},
        {"kind": "signed_in"},
        {"actor": "owner"},
        {"result": "allowed"},
        {"device": None},
        {"ip": "203.0.113.8"},
        {"country": ""},
        {"details": {"method": "password_totp"}},
        {"prev_hash": bytes(32)},
    ],
    ids=lambda change: next(iter(change)),
)
def test_every_change_gives_another_hash(change: dict[str, Any]) -> None:
    assert hash_of(replace(example(2), **change)) != example(2).hash


def test_what_only_looks_different_gives_the_same_hash() -> None:
    entry = example(2)
    turned = dict(reversed(entry.details.items()))
    assert list(turned) != list(entry.details)
    assert hash_of(replace(entry, details=turned)) == entry.hash
    in_colombo = entry.at.astimezone(timezone(timedelta(hours=5, minutes=30)))
    assert hash_of(replace(entry, at=in_colombo)) == entry.hash


def test_an_entry_of_an_unknown_format_has_no_hash() -> None:
    assert hash_of(replace(example(2), format=2)) is None


# The walk


def with_its_hash_again(entry: Entry, **change: Any) -> Entry:
    """Somebody changed it, and was clever enough to calculate its hash again."""
    changed = replace(entry, **change)
    return replace(changed, hash=hash_of(changed) or b"")


def test_nothing_is_broken_in_a_good_chain() -> None:
    assert first_broken([], START) is None
    assert first_broken(chain(5), START) is None
    assert first_broken([example(1), example(2)], START) is None


@pytest.mark.parametrize("number", [1, 3, 5])
@pytest.mark.parametrize(
    "change",
    [{"result": "blocked"}, {"hash": bytes(32)}, {"format": 2}],
    ids=lambda change: next(iter(change)),
)
def test_a_changed_entry_is_named(number: int, change: dict[str, Any]) -> None:
    entries = chain(5)
    entries[number - 1] = replace(entries[number - 1], **change)
    assert first_broken(entries, START) == number


@pytest.mark.parametrize("number", [1, 3, 4])
def test_a_missing_entry_is_named_by_the_number_that_is_not_there(number: int) -> None:
    entries = chain(5)
    del entries[number - 1]
    assert first_broken(entries, START) == number


def test_the_first_break_counts_and_not_the_last() -> None:
    entries = chain(5)
    for number in (2, 4):
        entries[number - 1] = replace(entries[number - 1], kind="signed_out")
    assert first_broken(entries, START) == 2


def test_who_calculates_the_hash_again_is_found_at_the_next_entry() -> None:
    entries = chain(5)
    entries[2] = with_its_hash_again(entries[2], result="blocked")
    assert first_broken(entries, START) == 4


def test_a_number_that_was_left_out_is_named_although_all_hashes_fit() -> None:
    entries = chain(3)
    entries[2] = with_its_hash_again(entries[2], seq=4)
    assert first_broken(entries, START) == 3


def test_entries_in_another_order_or_twice_do_not_fit() -> None:
    one, two, three = chain(3)
    assert first_broken([one, three, two], START) == 2
    assert first_broken([one, two, two, three], START) == 3


def test_a_part_in_the_middle_holds_on_to_the_entry_before_it() -> None:
    before = Link(1000, b"the hash of the entry with 1000.")
    part = chain(3, after=before)
    assert [entry.seq for entry in part] == [1001, 1002, 1003]
    assert first_broken(part, before) is None
    assert first_broken(part, Link(1000, bytes(32))) == 1001
    assert first_broken(part, START) == 1
    part[1] = replace(part[1], actor="system")
    assert first_broken(part, before) == 1002
