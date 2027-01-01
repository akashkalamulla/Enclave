"""What the database remembers about the jobs of the worker. So nothing is forgotten while the PC sleeps."""

from datetime import datetime
from enum import StrEnum, auto

from sqlalchemy import BigInteger, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column

from enclave.db import Base


class JobName(StrEnum):
    DELIVER_ALERTS = auto()
    LOOK_FOR_LEFT_JOBS = auto()


class TimedJob(Base):
    """One job. Its row comes with its first run."""

    __tablename__ = "timed_job"
    __table_args__ = (CheckConstraint("failures >= 0", name="failures"),)

    name: Mapped[str] = mapped_column(primary_key=True)
    # When the last run that was finished began. A run that was stopped in the middle does not count
    last_run_at: Mapped[datetime | None]
    # Until then somebody works on it
    running_until: Mapped[datetime | None]
    # Counts up with each run. Only who has the newest number may write down how it ended
    run: Mapped[int] = mapped_column(BigInteger, server_default="0")
    # In a row
    failures: Mapped[int] = mapped_column(server_default="0")
    next_try_at: Mapped[datetime | None]
