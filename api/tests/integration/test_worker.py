"""The worker as a whole: what it does on a bad day, and that no part of it can end unnoticed (D38)."""

import asyncio
import json
import os
import signal
import sys
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import timedelta
from functools import partial
from pathlib import Path

import database
import pytest
import redis_server
from browser import Browser
from fakes.clock import WorkerClock
from fakes.door import Door
from fakes.mail_server import Does, FakeMailServer
from fastapi import FastAPI
from helpers import SETTINGS, Sql, happens, until
from pydantic import SecretStr
from redis.asyncio import Redis
from signing_in import NO, sign_in
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine
from worker import running_worker, worker_settings

from enclave import queue as the_queue
from enclave.alerts.sending import SendingParts, Sent, deliver_alerts
from enclave.config import WorkerSettings
from enclave.events import Kind
from enclave.jobs import JobName
from enclave.logs import configure_logging
from enclave.news import Announcer
from enclave.queue import Queue, QueueJob
from enclave.worker import alive
from enclave.worker import postman as the_postman
from enclave.worker import program as the_program
from enclave.worker.postman import Postman
from enclave.worker.program import run_worker

MINUTE = timedelta(minutes=1)
# For what comes sooner or later. A program of its own needs 4 seconds to start, and much more on a busy PC
PATIENCE = 30


@pytest.fixture
def redis_url(redis: Redis) -> SecretStr:
    """The server and the worker share it."""
    return redis_server.address()


@pytest.fixture
async def mail() -> AsyncIterator[FakeMailServer]:
    async with FakeMailServer() as server:
        yield server


@pytest.fixture
def settings(phone: object, redis_url: SecretStr, mail: FakeMailServer) -> WorkerSettings:
    """For the worker. The owner has finished the setup."""
    configure_logging(SETTINGS)
    return worker_settings(f"smtp://127.0.0.1:{mail.port}")


@pytest.fixture
def now() -> WorkerClock:
    return WorkerClock()


@pytest.fixture(autouse=True)
def own_sign_of_life(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(alive, "FILE", tmp_path / "alive")


@pytest.fixture
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(the_postman, "LOOK_SECONDS", 0.05)
    monkeypatch.setattr(the_program, "TICK_SECONDS", 0.05)


async def is_alive() -> bool:
    return alive.is_alive()


# A good day


async def test_the_email_about_a_wrong_sign_in_comes_at_once(
    app: FastAPI,
    settings: WorkerSettings,
    mail: FakeMailServer,
    now: WorkerClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # So only the job in the queue can be the reason. Without it, the email would need a minute
    monkeypatch.setattr(the_postman, "LOOK_SECONDS", 60)
    async with running_worker(settings, now):
        await until(is_alive)
        await asyncio.sleep(1.1)
        assert await sign_in(Browser(app), "123456", password="wrong") == NO
        async with asyncio.timeout(PATIENCE):
            await mail.took_one.wait()
    assert mail.subjects == ["Wrong sign-in"]


async def test_without_redis_it_comes_within_ten_seconds(
    app: FastAPI, settings: WorkerSettings, mail: FakeMailServer, now: WorkerClock
) -> None:
    gone = settings.model_copy(update={"redis_url": SETTINGS.redis_url})
    async with running_worker(gone, now):
        await until(is_alive)
        assert await sign_in(Browser(app), "123456", password="wrong") == NO
        # This is no patience: the ten seconds are what we promise (D38)
        async with asyncio.timeout(10):
            await mail.took_one.wait()
    assert mail.subjects == ["Wrong sign-in"]


@pytest.mark.usefixtures("quick")
async def test_every_minute_it_looks_for_the_jobs_of_a_killed_worker(
    settings: WorkerSettings, redis: Redis, now: WorkerClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def left() -> int:
        return int((await redis.xpending("enclave:jobs", "enclave"))["pending"])

    async def nothing_left() -> bool:
        return await left() == 0

    monkeypatch.setattr(the_queue, "LEFT_AFTER_SECONDS", 0.2)
    queue = Queue(settings.redis_url)
    await queue.put(QueueJob.LOOK_FOR_ALERTS)
    await queue.close()
    await redis.xgroup_create("enclave:jobs", "enclave", id="0")
    await redis.xreadgroup("enclave", "worker", {"enclave:jobs": ">"})
    async with running_worker(settings, now):
        # Its first look, right after the start, is too early
        await asyncio.sleep(0.15)
        assert await left() == 1
        await asyncio.sleep(0.2)
        now.forward(MINUTE)
        await until(nothing_left, PATIENCE)


# What only time brings


async def until_it_has_run(sql: Sql, job: JobName, times: int) -> None:
    """From its beginning to its end."""

    async def has_run() -> bool:
        return await ended_runs(sql, job) >= times

    await until(has_run, PATIENCE)


async def ended_runs(sql: Sql, job: JobName) -> int:
    found = await sql("SELECT run FROM timed_job WHERE name = :job AND running_until IS NULL", job=job)
    return found[0][0] if found else 0


@pytest.mark.usefixtures("quick")
async def test_every_five_minutes_it_looks_if_the_log_still_has_to_hear_something(
    settings: WorkerSettings, mail: FakeMailServer, now: WorkerClock, sql: Sql
) -> None:
    """After a flood no further try comes, so no request writes the last joint entry."""
    # It is a second after a time like 10:10. So the next one, 10:15, does not come by itself during this test
    now.forward(timedelta(seconds=601 - now().timestamp() % 600))
    async with running_worker(settings, now):
        await until_it_has_run(sql, JobName.WRITE_JOINT_ENTRY, 1)
        await sql("UPDATE joint_entry SET told_at = now() - interval '1 hour', addresses = 179, tries = 712")
        await asyncio.sleep(0.2)
        assert mail.subjects == []
        now.forward(5 * MINUTE)
        async with asyncio.timeout(PATIENCE):
            await mail.took_one.wait()
    assert mail.subjects == ["Very many addresses tried to sign in"]
    assert "179 of them, with 712 tries" in mail.received[0].get_content()


@pytest.mark.usefixtures("quick")
async def test_at_four_at_night_it_deletes_everything_that_is_old_enough(
    settings: WorkerSettings, now: WorkerClock, sql: Sql
) -> None:
    job = JobName.DELETE_OLD_ROWS
    tomorrow = (now() + timedelta(days=1)).astimezone(settings.owner_timezone)
    now.forward(tomorrow.replace(hour=12, minute=0) - now())
    async with running_worker(settings, now):
        await until_it_has_run(sql, job, 1)
        # 3:55 at the owner's home, and then 4:05
        now.forward(timedelta(hours=15, minutes=55))
        await asyncio.sleep(0.2)
        assert await ended_runs(sql, job) == 1
        now.forward(10 * MINUTE)
        await until_it_has_run(sql, job, 2)

        # More than the database takes in one step. And the PC sleeps over the next two nights
        await sql(
            "INSERT INTO logged_ip (ip, seen_at)"
            " SELECT number, now() - interval '3 days' FROM generate_series(1, 25000) AS number"
        )
        now.forward(timedelta(days=2))
        await until_it_has_run(sql, job, 3)
        assert await sql("SELECT count(*) FROM logged_ip") == [(0,)]
        await asyncio.sleep(0.2)
        assert await ended_runs(sql, job) == 3


# The mail server has a bad day


async def failures(sql: Sql) -> tuple[int, int]:
    """How often in a row, and how many entries the owner sees about it."""
    found = await sql("SELECT failures FROM timed_job WHERE name = 'deliver_alerts'")
    ((entries,),) = await sql("SELECT count(*) FROM audit_event WHERE kind = 'job_failed'")
    return (found[0][0] if found else 0), entries


async def is_told(sql: Sql) -> bool:
    """The owner has an entry about it. This one stays, also when everything works again."""
    return (await failures(sql))[1] == 1


@pytest.mark.usefixtures("quick")
async def test_a_dead_mail_server_makes_one_entry_until_everything_is_delivered(
    app: FastAPI, settings: WorkerSettings, mail: FakeMailServer, now: WorkerClock, sql: Sql
) -> None:
    async def until_tried(times: int) -> None:
        async def tried() -> bool:
            return (await failures(sql))[0] >= times

        await until(tried)

    async def each_was_tried() -> bool:
        return await sql("SELECT count(*) FROM alert_delivery WHERE attempts = 0") == [(0,)]

    async def until_it_works() -> None:
        async def works() -> bool:
            return (await failures(sql))[0] == 0

        await until(works)

    async with running_worker(settings, now):
        for entries in (1, 2):
            mail.shut()
            await happens(app, Kind.TEST_ALERT)
            await until_tried(1)
            assert await failures(sql) == (1, entries - 1), "once is no reason for an alert"
            await happens(app, Kind.TEST_ALERT)
            await until(each_was_tried)
            await asyncio.sleep(0.2)
            assert await failures(sql) == (1, entries - 1), "another one that fails once is no second time"
            for times in (2, 3, 4):
                now.forward(5 * MINUTE)
                await until_tried(times)
                assert (await failures(sql))[1] == entries
            await mail.open()
            now.forward(15 * MINUTE)
            await until_it_works()
    assert sorted(mail.subjects) == ["A job did not work"] * 2 + ["Test alert"] * 4


@pytest.mark.usefixtures("quick")
async def test_one_email_that_is_always_refused_makes_one_entry_too(
    app: FastAPI, settings: WorkerSettings, mail: FakeMailServer, now: WorkerClock, sql: Sql
) -> None:
    mail.does_with["Test alert"] = Does.REFUSES_IT

    async def the_other_ones_are_out() -> bool:
        """Written down too. Before that, a clock that jumps would send them a second time."""
        return await sql(
            """
            SELECT count(*) FROM alert_delivery JOIN audit_event ON seq = audit_seq
            WHERE kind = 'signed_in' AND delivered_at IS NULL
            """
        ) == [(0,)]

    async def tried_often() -> bool:
        return (await failures(sql))[0] >= 4

    async with running_worker(settings, now):
        await happens(app, Kind.TEST_ALERT)
        for _ in range(4):
            await happens(app, Kind.SIGNED_IN)
            await until(the_other_ones_are_out)
            now.forward(15 * MINUTE)
        await until(tried_often)
    assert mail.subjects.count("New sign-in") == 4
    assert (await failures(sql))[1] == 1
    # This clock jumps while an email is on its way. So one can come twice, but always with the same number
    about_it = {email["Message-ID"] for email in mail.received if email["Subject"] == "A job did not work"}
    assert len(about_it) == 1


# Our own code has a bad day


class BreaksTwice:
    """A bug that hits the first two looks. It needs no email for that, so it hits at once."""

    def __init__(self) -> None:
        self._looks = 0
        self.third_look_is_done = asyncio.Event()

    async def __call__(self, parts: SendingParts) -> Sent:
        self._looks += 1
        if self._looks <= 2:
            raise ValueError("holiday.jpg")
        sent = await deliver_alerts(parts)
        self.third_look_is_done.set()
        return sent


@pytest.mark.usefixtures("quick")
async def test_a_good_look_that_overtakes_hides_no_failure(
    settings: WorkerSettings,
    now: WorkerClock,
    sql: Sql,
    migrator: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No look waits for the older ones. Two have failed here, and the third one is done before they can
    write that down."""
    monkeypatch.setattr(the_postman, "deliver_alerts", bug := BreaksTwice())
    await sql("INSERT INTO timed_job (name) VALUES ('deliver_alerts')")
    async with migrator.connect() as somebody_else:
        await somebody_else.execute(text("SELECT FROM timed_job FOR UPDATE"))
        async with running_worker(settings, now):
            async with asyncio.timeout(PATIENCE):
                await bug.third_look_is_done.wait()
            await somebody_else.rollback()
            await until(partial(is_told, sql))


@pytest.mark.usefixtures("quick")
async def test_a_bug_in_the_sending_gets_a_code_and_the_worker_goes_on(
    app: FastAPI,
    settings: WorkerSettings,
    mail: FakeMailServer,
    now: WorkerClock,
    sql: Sql,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """It hits as soon as the worker looks. So no email was tried, and it counts anyway."""
    monkeypatch.setattr(the_postman, "deliver_alerts", BreaksTwice())
    async with running_worker(settings, now), asyncio.timeout(PATIENCE):
        await mail.took_one.wait()
    # Twice in a row is an alert, like for every other job. The email about it is the first that works again
    assert mail.subjects == ["A job did not work"]
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    # Mostly it is one line. A good look that overtakes the second bug makes it two, with the same code
    bugs = [line for line in lines if line["event"] == "deliver_alerts_failed"]
    ((kind, ref),) = {(bug["kind"], bug["ref"]) for bug in bugs}
    assert kind == "ValueError" and ref.startswith("E-")
    assert "holiday" not in json.dumps(lines)


@pytest.mark.usefixtures("quick")
async def test_a_bug_with_one_email_counts_each_time_that_this_email_is_tried(
    app: FastAPI,
    settings: WorkerSettings,
    mail: FakeMailServer,
    now: WorkerClock,
    sql: Sql,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """In between it is not due, so nothing breaks. That does not mean that it works again."""
    mail.does = Does.REFUSES_IT

    async def breaks_after_a_try(parts: SendingParts) -> Sent:
        sent = await deliver_alerts(parts)
        if sent.failed:
            raise ValueError
        return sent

    async def is_noted() -> bool:
        return await failures(sql) == (1, 0)

    monkeypatch.setattr(the_postman, "deliver_alerts", breaks_after_a_try)
    async with running_worker(settings, now):
        await happens(app, Kind.TEST_ALERT)
        await until(is_noted)
        await asyncio.sleep(0.2)
        assert await is_noted()
        now.forward(MINUTE)
        await until(partial(is_told, sql))


@pytest.mark.usefixtures("quick")
async def test_two_errors_with_good_looks_in_between_are_not_two_in_a_row(
    settings: WorkerSettings, now: WorkerClock, sql: Sql, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The database did not answer once in May and once in June, and no email went out in between."""
    breaks_once = asyncio.Event()

    async def breaks_now_and_then(parts: SendingParts) -> Sent:
        if breaks_once.is_set():
            breaks_once.clear()
            raise OSError
        return await deliver_alerts(parts)

    monkeypatch.setattr(the_postman, "deliver_alerts", breaks_now_and_then)
    async with running_worker(settings, now):
        for _ in range(2):
            breaks_once.set()
            # It is written down, and then many looks are fine
            await asyncio.sleep(0.5)
            assert not breaks_once.is_set()
    assert await failures(sql) == (1, 0)


async def returns() -> None: ...


async def breaks() -> None:
    raise ValueError("holiday.jpg")


async def is_cancelled_by_somebody_else() -> None:
    raise asyncio.CancelledError


@pytest.mark.parametrize("dies", [returns, breaks, is_cancelled_by_somebody_else])
@pytest.mark.parametrize(
    ("owner", "part"), [(Announcer, "run"), (Queue, "work"), (Postman, "run"), (the_program, "_keep_time")]
)
async def test_when_one_part_ends_the_whole_worker_ends_with_an_error(
    owner: object,
    part: str,
    dies: Callable[[], Awaitable[None]],
    settings: WorkerSettings,
    now: WorkerClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Otherwise it looks healthy, and nobody hears that a part of it is missing."""
    monkeypatch.setattr(owner, part, lambda *_: dies())
    with pytest.raises(ExceptionGroup):
        async with asyncio.timeout(PATIENCE):
            await run_worker(settings, now)


# Is it alive?


@pytest.mark.usefixtures("quick")
async def test_it_is_healthy_as_long_as_the_database_answers(
    settings: WorkerSettings, mail: FakeMailServer, now: WorkerClock
) -> None:
    mail.shut()
    async with Door("postgres", 5432) as door:
        url = database.address("db_app_url", host="127.0.0.1", port=door.port)
        alone = settings.model_copy(update={"db_app_url": url, "redis_url": SETTINGS.redis_url})
        assert not alive.is_alive()
        async with running_worker(alone, now):
            # The real build has no mail server, and signing in works without Redis
            await until(is_alive)
            await door.shut()
            await asyncio.sleep(0.2)
            last_sign = alive.FILE.stat().st_mtime_ns
            await asyncio.sleep(0.3)
            assert alive.FILE.stat().st_mtime_ns == last_sign
            await door.open()

            async def has_a_new_sign() -> bool:
                return alive.FILE.stat().st_mtime_ns > last_sign

            await until(has_a_new_sign)


@pytest.mark.parametrize(("age", "healthy"), [(0, True), (55, True), (65, False), (-55, True), (-65, False)])
def test_a_sign_of_life_counts_for_a_minute(age: int, healthy: bool) -> None:
    """One from the future too: somebody has set the clock back, and then the worker died."""
    alive.note()
    then = time.time() - age
    os.utime(alive.FILE, (then, then))
    assert alive.is_alive() is healthy


# As a program of its own


class Program:
    """python -m enclave.worker, with its own folder of secret files."""

    def __init__(self, folder: Path, settings: WorkerSettings) -> None:
        self.folder = folder
        self._secrets = folder / "secrets"
        self._secrets.mkdir()
        for name in ("db_app_url", "redis_url", "smtp_url"):
            (self._secrets / name).write_text(getattr(settings, name).get_secret_value())

    async def start(self, *, first: str = "", env: str = "prod") -> asyncio.subprocess.Process:
        """`first` is code that runs before it."""
        code = f"""
import sys
from pathlib import Path
from enclave.worker.__main__ import main
{first}
sys.exit(main(Path(sys.argv[1])))
"""
        return await asyncio.create_subprocess_exec(
            sys.executable,
            "-c",
            code,
            str(self._secrets),
            env={
                **os.environ,
                "ENCLAVE_ENV": env,
                "OWNER_TIMEZONE": "Asia/Colombo",
                "TMPDIR": str(self.folder),
            },
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )

    async def begins_to_work(self) -> None:
        async def has_a_sign_of_life() -> bool:
            return (self.folder / "enclave-worker-alive").exists()

        await until(has_a_sign_of_life, PATIENCE)


@pytest.fixture
def program(tmp_path: Path, settings: WorkerSettings) -> Program:
    return Program(tmp_path, settings)


async def output_of(process: asyncio.subprocess.Process) -> str:
    """Everything that it said until its end."""
    async with asyncio.timeout(PATIENCE):
        return (await process.communicate())[0].decode()


async def test_docker_stops_it_in_time_and_it_ends_with_0(
    app: FastAPI, program: Program, mail: FakeMailServer
) -> None:
    mail.does = Does.HOLDS_IT
    await happens(app, Kind.TEST_ALERT)
    process = await program.start()
    await program.begins_to_work()
    # In the middle of an email
    await mail.holds_one.wait()
    process.send_signal(signal.SIGTERM)
    said = await output_of(process)
    assert process.returncode == 0, said
    assert '"level": "error"' not in said
    # So that the owner sees in the log that it runs
    assert '"event": "worker_started"' in said


async def test_when_a_part_dies_it_ends_with_1_and_says_where(program: Program) -> None:
    process = await program.start(
        first="""
from enclave.news import Announcer
async def breaks(self):
    raise ValueError("holiday.jpg")
Announcer.run = breaks
"""
    )
    said = await output_of(process)
    assert process.returncode == 1
    _started, line = [json.loads(line) for line in said.splitlines()]
    assert (line["event"], line["kind"], line["level"]) == ("worker_failed", "ValueError", "error")
    assert line["ref"].startswith("E-") and "holiday" not in said


async def test_without_a_secret_file_it_does_not_start(program: Program) -> None:
    (program.folder / "secrets" / "smtp_url").unlink()
    process = await program.start()
    said = await output_of(process)
    assert process.returncode == 1
    assert "Missing, empty or not readable: secrets/smtp_url" in said


async def test_while_building_it_ends_when_the_code_changes(program: Program) -> None:
    """Then Docker starts it again with the new code. So it must not end with 0."""
    code = program.folder / "code" / "deep" / "one.py"
    code.parent.mkdir(parents=True)
    code.write_text("1")
    its_code = str(program.folder / "code" / "__init__.py")
    process = await program.start(env="dev", first=f"import enclave; enclave.__file__ = {its_code!r}")
    await program.begins_to_work()
    # It looks every second
    await asyncio.sleep(1.5)
    assert process.returncode is None
    later = code.stat().st_mtime + 1
    os.utime(code, (later, later))
    said = await output_of(process)
    assert process.returncode == 1
    assert "code_changed" in said
    # This is no error, so it must not look like one
    assert "Traceback" not in said
