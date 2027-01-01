"""The chain of the audit log: what an entry is, how its hash is calculated, and where a chain breaks.

It knows no database and no web. So fixed examples can test it, and old entries can be checked for ever.
"""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any, NamedTuple

# How a new entry is calculated. An old entry keeps its own number, so a new format needs a new function
# next to `_format_1`, and never a change in it
FORMAT = 1


class Link(NamedTuple):
    """One place in the chain: the number and the hash of an entry. The next entry holds on to it."""

    seq: int
    hash: bytes


# The place before the first entry
START = Link(0, bytes(32))


@dataclass(frozen=True, kw_only=True)
class Entry:
    """One event, with the same names as the columns of the table."""

    seq: int
    format: int
    at: datetime
    kind: str
    actor: str
    result: str
    device: str | None
    ip: str | None
    country: str | None
    details: dict[str, Any]
    prev_hash: bytes
    hash: bytes

    @property
    def link(self) -> Link:
        return Link(self.seq, self.hash)


def next_entry(
    before: Link,
    *,
    at: datetime,
    kind: str,
    actor: str,
    result: str,
    details: dict[str, Any],
    device: str | None = None,
    ip: str | None = None,
    country: str | None = None,
) -> Entry:
    """The entry after `before`. Take the time and the details exactly as the database gives them back."""
    entry = Entry(
        seq=before.seq + 1,
        format=FORMAT,
        at=at,
        kind=kind,
        actor=actor,
        result=result,
        device=device,
        ip=ip,
        country=country,
        details=details,
        prev_hash=before.hash,
        hash=b"",
    )
    return replace(entry, hash=_format_1(entry))


def hash_of(entry: Entry) -> bytes | None:
    """The hash that this entry must have, calculated again. None if its format is not known."""
    return _format_1(entry) if entry.format == 1 else None


def first_broken(entries: Sequence[Entry], before: Link) -> int | None:
    """Walk through the entries and give back the first number that does not fit. None: all of them fit.

    `entries` is one part of the log, the oldest first. `before` is the place in the chain just before it.
    At the beginning of the log that is START.
    When an entry is missing, the answer is the number that should be there, not the one that comes instead.
    """
    for entry in entries:
        expected = before.seq + 1
        if entry.seq != expected or entry.prev_hash != before.hash or hash_of(entry) != entry.hash:
            return expected
        before = entry.link
    return None


def _format_1(entry: Entry) -> bytes:
    event = {
        "format": entry.format,
        "seq": entry.seq,
        # Always with six digits after the second. Python leaves them out when they are all zero
        "at": entry.at.astimezone(UTC).isoformat(timespec="microseconds"),
        "kind": entry.kind,
        "actor": entry.actor,
        "result": entry.result,
        "device": entry.device,
        "ip": entry.ip,
        "country": entry.country,
        "details": entry.details,
    }
    # The same event gives the same text every time: sorted names, no spaces
    text = json.dumps(event, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(entry.prev_hash + text.encode()).digest()
