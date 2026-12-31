"""The owner: the one person that Enclave belongs to."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, Index, false, func, text
from sqlalchemy.orm import Mapped, mapped_column

from enclave.db import Base


class Owner(Base):
    """Exactly one row. The database itself refuses a second one, also from two requests at the same time."""

    __tablename__ = "owner"
    __table_args__ = (
        Index("owner_only_one", text("(true)"), unique=True),
        # So a readable password can never get into the database, whatever the code does
        CheckConstraint("starts_with(password_hash, '$argon2id$')", name="password_hashed"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    email: Mapped[str]
    password_hash: Mapped[str]
    must_change_password: Mapped[bool] = mapped_column(server_default=false())
