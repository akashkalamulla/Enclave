"""Timed jobs: a missed one runs once, nobody starts one twice, and one that hangs is stopped (D38)."""

import asyncio
import gc
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime, timedelta
from functools import partial
from zoneinfo import ZoneInfo

import database
import pytest
from audit_log import whole_log
from fakes.clock import WorkerClock
from fakes.door import Door
from fastapi import FastAPI
from helpers import Sql, until
from signing_in import at_the_same_moment
from sqlalchemy.exc import PendingRollbackError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from enclave.db import make_engine
from enclave.jobs import JobName
from enclave.worker import clock as the_clock
from enclave.worker.clock import Clock, TimedWork
from enclave.worker.plans import Daily

MINUTE = timedelta(minutes=1)
DAY = timedelta(days=1)

type Sessions = async_sessionmaker[AsyncSession]


class Job:
    """A job that does what a test wants, and counts how often it began."""

    def __init__(self, *, holds: bool = False, fails: bool = False) -> None:
        self.runs = 0
        self.holds = holds
        self.fails = fails
        self.began = asyncio.Event()
        self.was_stopped = False
        self._goes_on = asyncio.Event()

    async def __call__(self) -> None:
        self.runs += 1
        self.began.set()
        if self.holds:
            try:
                await self._goes_on.wait()
            except asyncio.CancelledError:
                # It still has to clean up
                await asyncio.sleep(0.05)
                self.was_stopped = True
                raise
        if self.fails:
            raise ValueError("a text that nobody may see")

    def go_on(self) -> None:
        self._goes_on.set()


def timed(job: Job, *, name: JobName = JobName.LOOK_FOR_LEFT_JOBS, longest: timedelta = MINUTE) -> TimedWork:
    """Planned for an hour ago, and then every day at this time."""
    an_hour_ago = datetime.now(UTC) - timedelta(hours=1)
    return TimedWork(name, Daily(an_hour_ago.time(), ZoneInfo("UTC")), longest, job)


class MakesAnErrorOfAStop(async_sessionmaker[AsyncSession]):
    """SQLAlchemy does that now and then: when somebody stops a command at a bad moment, an error
    like PendingRollbackError comes out. Here it always happens, but only once."""

    def __init__(self, real: Sessions) -> None:
        super().__init__(**real.kw)
        self.is_due = asyncio.Event()
        self.waits = asyncio.Event()

    @asynccontextmanager
    async def begin(self) -> AsyncIterator[AsyncSession]:  # type: ignore[override]
        if self.is_due.is_set():
            self.waits.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                self.is_due.clear()
                raise PendingRollbackError from None
        async with super().begin() as session:
            yield session


@pytest.fixture
def sessions(app: FastAPI, tables: None) -> Sessions:
    found: Sessions = app.state.sessions
    return found


@pytest.fixture
def now() -> WorkerClock:
    return WorkerClock()


# When it starts


async def test_a_job_that_was_missed_for_two_weeks_runs_once(
    sessions: Sessions, now: WorkerClock, sql: Sql
) -> None:
    job = Job()
    clock = Clock(sessions, [timed(job)], now)
    await clock.tick()
    assert job.runs == 1, "it never ran before"
    now.forward(14 * DAY)
    for _ in range(3):
        await clock.tick()
    assert job.runs == 2
    ((last_run_at, running_until, failures),) = await sql(
        "SELECT last_run_at, running_until, failures FROM timed_job"
    )
    assert now() - MINUTE < last_run_at <= now()
    assert (running_until, failures) == (None, 0)
    now.forward(DAY)
    await clock.tick()
    assert job.runs == 3


@pytest.mark.parametrize("ran_before", [True, False])
async def test_two_clocks_at_the_same_moment_make_one_run(
    ran_before: bool, sessions: Sessions, now: WorkerClock, sql: Sql, migrator: AsyncEngine
) -> None:
    if ran_before:
        await sql("INSERT INTO timed_job (name) VALUES ('look_for_left_jobs')")
    job = Job()
    clocks = [Clock(sessions, [timed(job)], now) for _ in range(2)]
    # Who only reads still gets in. So both see that the job is due, and then both want to have it
    await at_the_same_moment(
        migrator, *(clock.tick() for clock in clocks), wait_for="LOCK TABLE timed_job IN EXCLUSIVE MODE"
    )
    assert job.runs == 1


@pytest.mark.parametrize("column", ["last_run_at", "running_until", "next_try_at"])
async def test_a_time_next_year_holds_no_job_back(
    column: str, sessions: Sessions, now: WorkerClock, sql: Sql
) -> None:
    """The clock of the PC was wrong when somebody wrote it down."""
    await sql(
        f"INSERT INTO timed_job (name, {column}) VALUES ('look_for_left_jobs', now() + interval '1 year')"
    )
    job = Job()
    await Clock(sessions, [timed(job)], now).tick()
    assert job.runs == 1


# Something happens in the middle of it


async def test_a_job_that_somebody_killed_comes_again_after_two_minutes(
    sessions: Sessions, now: WorkerClock
) -> None:
    job = Job(holds=True)
    killed = asyncio.create_task(Clock(sessions, [timed(job)], now).tick())
    await job.began.wait()
    killed.cancel()
    await asyncio.wait({killed})
    assert job.was_stopped

    job.holds = False
    after_the_restart = Clock(sessions, [timed(job)], now)
    now.forward(timedelta(seconds=110))
    await after_the_restart.tick()
    assert job.runs == 1
    now.forward(timedelta(seconds=10))
    await after_the_restart.tick()
    assert job.runs == 2


async def test_a_stop_that_gets_lost_in_the_database_stops_the_clock_anyway(
    sessions: Sessions, now: WorkerClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Otherwise the worker does not end when it should."""
    monkeypatch.setattr(the_clock, "SAY_SO_SECONDS", 0.01)
    job = Job(holds=True)
    bad_luck = MakesAnErrorOfAStop(sessions)
    tick = asyncio.create_task(Clock(bad_luck, [timed(job)], now).tick())
    await job.began.wait()
    bad_luck.is_due.set()
    await bad_luck.waits.wait()
    tick.cancel()
    ended, _ = await asyncio.wait({tick}, timeout=5)
    assert ended
    assert job.was_stopped


async def test_a_long_job_is_not_started_twice(
    sessions: Sessions, now: WorkerClock, sql: Sql, monkeypatch: pytest.MonkeyPatch
) -> None:
    """While it works, it says so again and again."""
    monkeypatch.setattr(the_clock, "SAY_SO_SECONDS", 0.01)
    job = Job(holds=True)
    long = asyncio.create_task(Clock(sessions, [timed(job)], now).tick())
    await job.began.wait()
    another_worker = Clock(sessions, [timed(job)], now)
    for _ in range(10):
        now.forward(MINUTE)
        said_so = "SELECT 1 FROM timed_job WHERE running_until > :soon"
        await until(partial(sql, said_so, soon=now() + 1.5 * MINUTE))
        await another_worker.tick()
    assert job.runs == 1
    job.go_on()
    await long
    assert await sql("SELECT running_until FROM timed_job") == [(None,)]


async def test_after_a_sleep_in_the_middle_of_a_job_the_same_worker_does_not_start_it_again(
    sessions: Sessions, now: WorkerClock, sql: Sql
) -> None:
    job = Job(holds=True)
    clock = Clock(sessions, [timed(job)], now)
    slow = asyncio.create_task(clock.tick())
    await job.began.wait()
    now.forward(60 * MINUTE)
    await clock.tick()
    assert job.runs == 1
    job.go_on()
    await slow
    # What counts is when it began. Otherwise a planned time in the middle of it would be lost
    ((last_run_at,),) = await sql("SELECT last_run_at FROM timed_job")
    assert now() - 61 * MINUTE < last_run_at < now() - 59 * MINUTE
    now.forward(DAY)
    await clock.tick()
    assert job.runs == 2


@pytest.mark.parametrize("fails", [True, False])
@pytest.mark.parametrize("new_one_is_over", [True, False])
async def test_an_old_run_changes_nothing_any_more(
    fails: bool,
    new_one_is_over: bool,
    sessions: Sessions,
    now: WorkerClock,
    sql: Sql,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Its worker was away for an hour. In the meantime, another one has started the job again."""
    old, new = Job(holds=True, fails=fails), Job(holds=True)
    monkeypatch.setattr(the_clock, "SAY_SO_SECONDS", 0.2)
    late = asyncio.create_task(Clock(sessions, [timed(old)], now).tick())
    await old.began.wait()
    now.forward(60 * MINUTE)
    monkeypatch.undo()
    newer = asyncio.create_task(Clock(sessions, [timed(new)], now).tick())
    await new.began.wait()
    if new_one_is_over:
        new.go_on()
        await newer
    as_the_new_one_left_it = await sql("SELECT * FROM timed_job")
    # The old one still says that it is there, and then it ends
    await asyncio.sleep(0.3)
    old.go_on()
    await late
    assert await sql("SELECT * FROM timed_job") == as_the_new_one_left_it
    new.go_on()
    await newer
    ((last_run_at, failures),) = await sql("SELECT last_run_at, failures FROM timed_job")
    assert now() - MINUTE < last_run_at <= now()
    assert failures == 0


async def test_the_database_goes_away_while_a_job_works(
    now: WorkerClock, tables: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The job goes on. But nobody can write down how it ended, so it comes again."""
    monkeypatch.setattr(the_clock, "SAY_SO_SECONDS", 0.05)
    async with Door("postgres", 5432) as door:
        engine = make_engine(database.address("db_app_url", host="127.0.0.1", port=door.port))
        job = Job(holds=True)
        clock = Clock(async_sessionmaker(engine, expire_on_commit=False), [timed(job)], now)
        run = asyncio.create_task(clock.tick())
        await job.began.wait()
        await door.shut()
        await asyncio.sleep(0.2)
        job.go_on()
        await run
        assert not job.was_stopped
        with pytest.raises((SQLAlchemyError, OSError)):
            await clock.tick()
        await door.open()
        now.forward(2 * MINUTE)
        await clock.tick()
        assert job.runs == 2
        await engine.dispose()


# It fails


@pytest.mark.usefixtures("phone")
async def test_the_second_failure_in_a_row_makes_an_alert_and_no_other_one_does(
    sessions: Sessions, now: WorkerClock, sql: Sql
) -> None:
    job = Job(fails=True)
    clock = Clock(sessions, [timed(job)], now)
    entries = []
    for minutes in (0, 5, 15, 60, 60):
        now.forward(minutes * MINUTE)
        await clock.tick()
        entries.append(len(await whole_log(sql)))
    assert (job.runs, entries) == (5, [0, 1, 1, 1, 1])

    job.fails = False
    now.forward(60 * MINUTE)
    await clock.tick()
    assert await sql("SELECT failures, next_try_at FROM timed_job") == [(0, None)]
    job.fails = True
    now.forward(DAY)
    await clock.tick()
    assert len(await whole_log(sql)) == 1
    now.forward(5 * MINUTE)
    await clock.tick()
    log = [(entry.kind, entry.actor, entry.result, entry.details) for entry in await whole_log(sql)]
    assert log == [("job_failed", "system", "failed", {"job": "look_for_left_jobs"})] * 2
    assert await sql("SELECT audit_seq FROM alert ORDER BY audit_seq") == [(1,), (2,)]


async def test_after_each_failure_it_waits_longer(sessions: Sessions, now: WorkerClock) -> None:
    job = Job(fails=True)
    clock = Clock(sessions, [timed(job)], now)
    await clock.tick()
    for runs, minutes in enumerate((5, 15, 60, 60), start=1):
        await clock.tick()
        now.forward(minutes * MINUTE - timedelta(seconds=10))
        await clock.tick()
        assert job.runs == runs
        now.forward(timedelta(seconds=10))
        await clock.tick()
        assert job.runs == runs + 1


async def test_a_failure_has_a_code_in_the_log_and_no_text(
    sessions: Sessions, now: WorkerClock, capsys: pytest.CaptureFixture[str]
) -> None:
    await Clock(sessions, [timed(Job(fails=True))], now).tick()
    (line,) = capsys.readouterr().out.splitlines()
    told = json.loads(line)
    assert (told["event"], told["kind"]) == ("look_for_left_jobs_failed", "ValueError")
    assert told["ref"].startswith("E-")
    assert "nobody may see" not in line


# It hangs


@pytest.mark.usefixtures("phone")
async def test_a_job_that_hangs_is_stopped_and_counts_as_failed(
    sessions: Sessions, now: WorkerClock, sql: Sql
) -> None:
    job = Job(holds=True)
    clock = Clock(sessions, [timed(job, longest=timedelta(seconds=0.05))], now)
    async with asyncio.timeout(10):
        await clock.tick()
    assert job.was_stopped
    assert await sql("SELECT failures, running_until, last_run_at FROM timed_job") == [(1, None, None)]
    now.forward(5 * MINUTE)
    await clock.tick()
    assert [entry.kind for entry in await whole_log(sql)] == ["job_failed"]


async def test_a_job_that_does_not_want_to_stop_counts_as_failed_too(
    sessions: Sessions, now: WorkerClock, sql: Sql, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(the_clock, "STOP_SECONDS", 0.05)
    the_test_is_over = asyncio.Event()

    class Stubborn(Job):
        async def __call__(self) -> None:
            while not the_test_is_over.is_set():
                with suppress(asyncio.CancelledError):
                    await the_test_is_over.wait()

    clock = Clock(sessions, [timed(Stubborn(), longest=timedelta(seconds=0.05))], now)
    try:
        async with asyncio.timeout(3):
            await clock.tick()
    finally:
        the_test_is_over.set()
    assert await sql("SELECT failures, running_until FROM timed_job") == [(1, None)]


async def test_a_job_that_makes_an_error_of_its_stop_is_one_line_in_the_log(
    sessions: Sessions, now: WorkerClock, capsys: pytest.CaptureFixture[str]
) -> None:
    async def makes_an_error() -> None:
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            raise PendingRollbackError from None

    hangs = TimedWork(JobName.LOOK_FOR_LEFT_JOBS, timed(Job()).plan, timedelta(seconds=0.05), makes_an_error)
    await Clock(sessions, [hangs], now).tick()
    # Python complains when it throws something away whose error nobody has looked at
    gc.collect()
    (line,) = capsys.readouterr().out.splitlines()
    assert json.loads(line)["kind"] == "TimeoutError"


async def test_the_other_jobs_go_on_while_one_hangs(sessions: Sessions, now: WorkerClock, sql: Sql) -> None:
    hangs, works = Job(holds=True), Job()
    clock = Clock(sessions, [timed(hangs), timed(works, name=JobName.DELIVER_ALERTS)], now)
    stuck = asyncio.create_task(clock.tick())
    await hangs.began.wait()
    await until(partial(sql, "SELECT 1 FROM timed_job WHERE last_run_at IS NOT NULL"))
    now.forward(DAY)
    async with asyncio.timeout(10):
        await clock.tick()
    assert (hangs.runs, works.runs) == (1, 2)
    hangs.go_on()
    await stuck


async def test_one_job_that_fails_stops_no_other_one(sessions: Sessions, now: WorkerClock, sql: Sql) -> None:
    fails, works = Job(fails=True), Job(holds=True)
    clock = Clock(sessions, [timed(fails), timed(works, name=JobName.DELIVER_ALERTS)], now)
    tick = asyncio.create_task(clock.tick())
    await until(partial(sql, "SELECT 1 FROM timed_job WHERE failures = 1"))
    works.go_on()
    await tick
    assert await sql("SELECT name FROM timed_job WHERE last_run_at IS NOT NULL") == [("deliver_alerts",)]
