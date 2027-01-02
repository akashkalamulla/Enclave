"""What a try leaves behind: how it is counted (D39)."""

from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo, available_timezones

import pytest
from helpers import Sql
from sqlalchemy import DateTime, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from enclave.auth.sessions import AuthMethod
from enclave.auth.sign_in import Mistake
from enclave.auth.traces import QUARTER, LoginAttempt, count_attempt, quarter_of

COLOMBO = ZoneInfo("Asia/Colombo")


async def count(server: AsyncSession, **other: Any) -> None:
    """Count this try. Inside one test all of them have the same time, because it is one transaction."""
    one: dict[str, Any] = {
        "ip": "203.0.113.7",
        "method": AuthMethod.APP_CODE,
        "result": "refused",
        "reason": Mistake.WRONG_CODE,
    }
    await count_attempt(server, **{**one, **other})


async def tries(server: AsyncSession) -> list[int]:
    return sorted(await server.scalars(select(LoginAttempt.tries)))


async def test_the_same_try_again_makes_no_new_row(server: AsyncSession) -> None:
    await count(server)
    await count(server)
    found = (await server.scalars(select(LoginAttempt))).one()
    assert (found.ip, found.method, found.result) == ("203.0.113.7", "password_totp", "refused")
    assert (found.reason, found.tries) == ("wrong_code", 2)


@pytest.mark.parametrize(
    "other",
    [
        {"ip": "203.0.113.8"},
        {"ip": None},
        {"method": AuthMethod.RECOVERY_CODE},
        {"result": "blocked"},
        {"reason": Mistake.WRONG_PASSWORD},
        {"reason": None},
    ],
)
async def test_another_address_or_another_reason_is_a_row_of_its_own(
    other: dict[str, str | None], server: AsyncSession
) -> None:
    await count(server)
    await count(server, **other)
    assert await tries(server) == [1, 1]


async def test_all_addresses_without_a_place_share_one_row(server: AsyncSession) -> None:
    """For PostgreSQL, two empty fields are normally never the same. Here they must be."""
    for _ in range(3):
        await count(server, ip=None, result="signed_in", reason=None)
    assert await tries(server) == [3]


async def test_the_next_quarter_of_an_hour_is_a_row_of_its_own(server: AsyncSession, sql: Sql) -> None:
    await count(server)
    await server.commit()
    await sql("UPDATE login_attempt SET starts_at = starts_at - interval '15 minutes'")
    await count(server)
    assert await tries(server) == [1, 1]


async def test_ten_to_midnight_and_ten_past_it_are_two_days(server: AsyncSession) -> None:
    """Colombo is 5 hours 30 minutes ahead of world time. A full hour there would go over midnight."""
    late = datetime(2027, 1, 5, 23, 50, tzinfo=COLOMBO)
    for moment, start in {
        late: datetime(2027, 1, 5, 23, 45, tzinfo=COLOMBO),
        late + timedelta(minutes=20): datetime(2027, 1, 6, tzinfo=COLOMBO),
    }.items():
        assert await server.scalar(select(quarter_of(literal(moment, DateTime(timezone=True))))) == start


def test_every_midnight_is_a_border_wherever_the_owner_lives() -> None:
    for name in available_timezones():
        first = datetime(2027, 1, 1, tzinfo=ZoneInfo(name))
        for day in range(366):
            midnight = first + timedelta(days=day)
            assert midnight.timestamp() % QUARTER.total_seconds() == 0, midnight
