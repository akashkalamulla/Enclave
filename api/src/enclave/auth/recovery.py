"""The recovery codes. Each one works once in place of the code from the app."""

import secrets
from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, Field, SecretStr
from sqlalchemy import CheckConstraint, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from enclave.auth.passwords import Passwords
from enclave.db import Base
from enclave.readable import ALPHABET

CODES_IN_A_SET = 10
_SIGNS = 8

# What people type when they read a code from paper
_MISREAD = str.maketrans({"O": "0", "I": "1", "L": "1", "-": None, " ": None})


def _signs_only(typed: SecretStr) -> SecretStr:
    signs = typed.get_secret_value().upper().translate(_MISREAD)
    if len(signs) != _SIGNS or not set(signs) <= set(ALPHABET):
        raise ValueError("no recovery code looks like this")
    return SecretStr(signs)


# A typed code. Small letters are fine, and so is a code without the line in the middle
RecoveryCodeText = Annotated[SecretStr, Field(max_length=20), AfterValidator(_signs_only)]


class RecoveryCode(Base):
    __tablename__ = "recovery_code"
    __table_args__ = (CheckConstraint("starts_with(code_hash, '$argon2id$')", name="code_hashed"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    # All codes of one set have the same salt, so one calculation is enough to find a code
    code_hash: Mapped[str] = mapped_column(unique=True)
    used_at: Mapped[datetime | None]


async def new_set(passwords: Passwords) -> dict[str, str]:
    """Ten new codes, and the hash of each. The owner sees the codes once, and only the hashes are saved."""
    codes = ["".join(secrets.choice(ALPHABET) for _ in range(_SIGNS)) for _ in range(CODES_IN_A_SET)]
    first = await passwords.hash(SecretStr(codes[0]))
    hashes = [first] + [await passwords.hash_like(SecretStr(code), first) for code in codes[1:]]
    return {f"{code[:4]}-{code[4:]}": hashed for code, hashed in zip(codes, hashes, strict=True)}


async def codes_left(session: AsyncSession) -> int:
    """How many codes of the owner still work."""
    found = select(func.count()).select_from(RecoveryCode).where(RecoveryCode.used_at.is_(None))
    return await session.scalar(found) or 0
