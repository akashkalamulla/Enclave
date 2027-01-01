from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from enclave.owner import Owner

HASH = "$argon2id$v=19$m=65536,t=3,p=4$c29tZXNhbHQ$aGFzaA"


async def test_the_server_makes_the_owner_once_reads_and_changes_it(server: AsyncSession) -> None:
    server.add(Owner(email="anna@example.com", password_hash=HASH))
    await server.flush()
    owner = (await server.scalars(select(Owner))).one()
    await server.refresh(owner)
    assert owner.id and owner.must_change_password is False
    assert abs(datetime.now(UTC) - owner.created_at) < timedelta(minutes=1)

    owner.password_hash = HASH.replace("aGFzaA", "bmV3")
    await server.flush()
    await server.refresh(owner)
    assert owner.password_hash.endswith("bmV3")


async def test_a_second_owner_is_refused(server: AsyncSession) -> None:
    server.add(Owner(email="anna@example.com", password_hash=HASH))
    await server.flush()
    server.add(Owner(email="ben@example.com", password_hash=HASH))
    with pytest.raises(IntegrityError, match="owner_only_one"):
        await server.flush()


@pytest.mark.parametrize("readable", ["geheim", "", "$2b$12$abc", " " + HASH])
async def test_a_password_that_is_not_hashed_is_refused(readable: str, server: AsyncSession) -> None:
    server.add(Owner(email="anna@example.com", password_hash=readable))
    with pytest.raises(IntegrityError, match="owner_password_hashed_check"):
        await server.flush()


async def test_wrong_codes_are_never_less_than_none(server: AsyncSession) -> None:
    server.add(Owner(email="anna@example.com", password_hash=HASH, wrong_codes=-1))
    with pytest.raises(IntegrityError, match="owner_wrong_codes_check"):
        await server.flush()


async def test_the_server_can_not_delete_the_owner(server: AsyncSession) -> None:
    with pytest.raises(DBAPIError, match="permission denied"):
        await server.execute(delete(Owner))
