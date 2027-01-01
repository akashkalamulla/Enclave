"""The recovery codes. Each one works once in place of the code from the app."""

import secrets
from datetime import datetime
from uuid import UUID

from pydantic import SecretStr
from sqlalchemy import CheckConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from enclave.auth.passwords import Passwords
from enclave.db import Base
from enclave.readable import ALPHABET

CODES_IN_A_SET = 10
_SIGNS = 8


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
