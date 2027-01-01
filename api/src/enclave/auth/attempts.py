"""The trace of every try to sign in, also of the good ones."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Mapped, mapped_column

from enclave.db import Base


class LoginAttempt(Base):
    """The server can only add a row. It can't read, change or delete one."""

    __tablename__ = "login_attempt"
    # Without this, SQLAlchemy asks for the new id, and that needs the right to read
    __table_args__ = {"implicit_returning": False}  # noqa: RUF012

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    method: Mapped[str]
    result: Mapped[str]
    reason: Mapped[str | None]
