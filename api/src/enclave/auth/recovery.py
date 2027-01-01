"""The recovery codes. Each one works once in place of the code from the app."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from enclave.db import Base


class RecoveryCode(Base):
    __tablename__ = "recovery_code"
    __table_args__ = (CheckConstraint("starts_with(code_hash, '$argon2id$')", name="code_hashed"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    # All codes of one set have the same salt, so one calculation is enough to find a code
    code_hash: Mapped[str] = mapped_column(unique=True)
    used_at: Mapped[datetime | None]
