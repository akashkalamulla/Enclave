"""What the database itself refuses, whatever the code of the server does."""

from datetime import timedelta

import pytest
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from enclave.auth.attempts import LoginAttempt
from enclave.auth.recovery import RecoveryCode
from enclave.auth.sessions import OwnerSession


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


async def test_the_server_can_only_add_an_attempt(server: AsyncSession) -> None:
    await server.execute(
        insert(LoginAttempt).values(method="password_totp", result="refused", reason="wrong_code")
    )
    for command in (select(LoginAttempt.id), delete(LoginAttempt), update(LoginAttempt).values(reason=None)):
        with pytest.raises(DBAPIError, match="permission denied"):
            async with server.begin_nested():
                await server.execute(command)


@pytest.mark.parametrize("table", [OwnerSession, RecoveryCode])
async def test_the_server_can_not_delete_a_trace(
    table: type[OwnerSession] | type[RecoveryCode], server: AsyncSession
) -> None:
    with pytest.raises(DBAPIError, match="permission denied"):
        await server.execute(delete(table))
