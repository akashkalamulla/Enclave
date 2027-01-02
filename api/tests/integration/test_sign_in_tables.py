"""What the database itself refuses, whatever the code of the server does."""

from contextlib import nullcontext
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from enclave.auth.recovery import RecoveryCode
from enclave.auth.sessions import OwnerSession
from enclave.auth.traces import LoginAttempt
from enclave.owner import Owner


def a_session(fingerprint: bytes = b"f" * 32) -> OwnerSession:
    return OwnerSession(
        token_hash=fingerprint, auth_method="password_totp", expires_at=func.now() + timedelta(hours=12)
    )


async def test_a_session_starts_active_and_not_ended(server: AsyncSession) -> None:
    server.add(a_session())
    await server.flush()
    found = (await server.scalars(select(OwnerSession).execution_options(populate_existing=True))).one()
    assert found.created_at == found.last_active_at
    assert found.expires_at - found.created_at == timedelta(hours=12)
    assert found.revoked_at is None


async def test_two_sessions_with_the_same_fingerprint_are_refused(server: AsyncSession) -> None:
    server.add_all([a_session(), a_session()])
    with pytest.raises(IntegrityError, match="session_token_hash_key"):
        await server.flush()


@pytest.mark.parametrize("fingerprint", [b"", b"the token itself", b"f" * 33])
async def test_a_session_without_a_real_fingerprint_is_refused(
    fingerprint: bytes, server: AsyncSession
) -> None:
    server.add(a_session(fingerprint))
    with pytest.raises(IntegrityError, match="session_token_hashed_check"):
        await server.flush()


async def test_the_server_can_not_make_a_session_longer(server: AsyncSession) -> None:
    with pytest.raises(DBAPIError, match="permission denied"):
        await server.execute(update(OwnerSession).values(expires_at=func.now() + timedelta(days=365)))


@pytest.mark.parametrize("readable", ["7Q4K9ZXC", "", "$2b$12$abc"])
async def test_a_recovery_code_that_is_not_hashed_is_refused(readable: str, server: AsyncSession) -> None:
    server.add(RecoveryCode(code_hash=readable))
    with pytest.raises(IntegrityError, match="recovery_code_code_hashed_check"):
        await server.flush()


async def test_the_server_can_not_change_a_recovery_code_into_another_one(server: AsyncSession) -> None:
    with pytest.raises(DBAPIError, match="permission denied"):
        await server.execute(update(RecoveryCode).values(code_hash="$argon2id$known-to-a-thief"))


@pytest.mark.parametrize(
    "changed", [{"starts_at": func.now()}, {"ip": None}, {"result": "signed_in"}, {"reason": None}]
)
async def test_the_server_can_not_change_an_attempt_into_another_one(
    changed: dict[str, object], server: AsyncSession
) -> None:
    with pytest.raises(DBAPIError, match="permission denied"):
        await server.execute(update(LoginAttempt).values(changed))


async def test_more_than_ten_wrong_codes_are_refused(server: AsyncSession) -> None:
    """Only ten count. So a list that grows for ever is a bug."""
    owner = Owner(email="anna@example.com", password_hash="$argon2id$x")
    server.add(owner)
    await server.flush()
    for count, refused in ((10, False), (11, True)):
        owner.wrong_code_times = [datetime(2027, 1, 5, tzinfo=UTC)] * count
        with (
            pytest.raises(IntegrityError, match="owner_wrong_code_times_check") if refused else nullcontext()
        ):
            await server.flush()
