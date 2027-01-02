"""How often each address has tried to sign in. A try is counted before its slow calculation (D39)."""

from datetime import datetime

from sqlalchemy import CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column

from enclave.db import Base


class IpLockout(Base):
    """One address that has tried, in the form of `enclave.ip`."""

    __tablename__ = "ip_lockout"
    __table_args__ = (CheckConstraint("tries >= 0 AND locks >= 0", name="counts"),)

    ip: Mapped[str] = mapped_column(primary_key=True)
    # Since its last lock
    tries: Mapped[int] = mapped_column(server_default="0")
    # So many in a row. Each one is longer than the one before
    locks: Mapped[int] = mapped_column(server_default="0")
    # Empty after a complete sign-in
    last_try_at: Mapped[datetime | None]
    locked_until: Mapped[datetime | None]
