"""The sessions: who is signed in, and for how long."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from enclave.db import Base


class OwnerSession(Base):
    """One sign-in of the owner. An ended one stays, as a trace."""

    __tablename__ = "session"
    # A fingerprint has 32 bytes. So the token itself, which is longer, can never get into the database
    __table_args__ = (CheckConstraint("octet_length(token_hash) = 32", name="token_hashed"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    token_hash: Mapped[bytes] = mapped_column(unique=True)
    auth_method: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    expires_at: Mapped[datetime]
    last_active_at: Mapped[datetime] = mapped_column(server_default=func.now())
    revoked_at: Mapped[datetime | None]
