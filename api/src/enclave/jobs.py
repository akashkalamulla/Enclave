"""What the database remembers about the jobs of the worker. So nothing is forgotten while the PC sleeps."""

from datetime import datetime
from enum import StrEnum, auto

from sqlalchemy import BigInteger, CheckConstraint, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from enclave.db import Base
from enclave.events import Actor, Kind, record_event

# When a job fails so often in a row, the owner gets an alert
TELL_AFTER = 2


class JobName(StrEnum):
    DELIVER_ALERTS = auto()
    LOOK_FOR_LEFT_JOBS = auto()
    WRITE_JOINT_ENTRY = auto()
    DELETE_OLD_ROWS = auto()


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


async def lock_job(session: AsyncSession, name: JobName) -> TimedJob:
    """The row of this job. Until the end of the transaction, nobody else can change it."""
    await session.execute(insert(TimedJob).values(name=name).on_conflict_do_nothing())
    found = await session.scalars(select(TimedJob).where(TimedJob.name == name).with_for_update())
    return found.one()


def note_success(job: TimedJob) -> None:
    """It works, or it works again. So the next failure is the first one of a new row."""
    job.failures = 0
    job.next_try_at = None


async def note_failure(session: AsyncSession, job: TimedJob, in_a_row: int) -> None:
    """It has failed so often in a row. The second time makes an alert, and the next one comes only
    after the job has worked again.

    Call it last, because it can write an entry into the audit log.
    """
    already_told = job.failures >= TELL_AFTER
    job.failures = max(job.failures, in_a_row)
    if in_a_row >= TELL_AFTER and not already_told:
        await record_event(session, Kind.JOB_FAILED, Actor.SYSTEM, None, job=JobName(job.name))
