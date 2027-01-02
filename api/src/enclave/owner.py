"""The owner: the one person that Enclave belongs to."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, DateTime, Index, false, func, select, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from enclave.db import Base


class Owner(Base):
    """Exactly one row. The database itself refuses a second one, also from two requests at the same time."""

    __tablename__ = "owner"
    __table_args__ = (
        Index("owner_only_one", text("(true)"), unique=True),
        # So a readable password can never get into the database, whatever the code does
        CheckConstraint("starts_with(password_hash, '$argon2id$')", name="password_hashed"),
        CheckConstraint("wrong_codes >= 0", name="wrong_codes"),
        CheckConstraint("cardinality(wrong_code_times) <= 10", name="wrong_code_times"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    email: Mapped[str]
    password_hash: Mapped[str]
    must_change_password: Mapped[bool] = mapped_column(server_default=false())
    # Empty: nobody has confirmed a code yet, and the setup may start again. After that it is closed for good
    setup_finished_at: Mapped[datetime | None]
    # The key of the authenticator app, locked with the key of the server
    totp_secret_enc: Mapped[bytes | None]
    # The newest step from which a code was used. Only a newer one is good
    totp_last_step: Mapped[int | None] = mapped_column(BigInteger)
    # In a row, and only those that came with the right password
    wrong_codes: Mapped[int] = mapped_column(server_default="0")
    # When they came, the oldest first. Ten of them in 24 hours close the codes from the app (D39)
    wrong_code_times: Mapped[list[datetime]] = mapped_column(
        ARRAY(DateTime(timezone=True)), server_default="{}"
    )
    # The number of an entry. The bell on the page counts only the alerts after it
    alerts_seen_up_to: Mapped[int] = mapped_column(BigInteger, server_default="0")


async def read_owner(sessions: async_sessionmaker[AsyncSession]) -> Owner | None:
    """How the owner is right now. The connection is free again after this, so a slow calculation can follow.

    Until it is done, somebody else may have changed the row. So the command that saves must check again.
    """
    async with sessions() as session:
        return await session.scalar(select(Owner))
