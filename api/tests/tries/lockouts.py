"""Feature 6: the lockouts. Strangers guess, from one address and from very many. The owner still gets in."""

import asyncio
import json
import re
import time
from collections import Counter
from collections.abc import Awaitable, Callable
from datetime import timedelta
from functools import partial
from http.client import HTTPConnection
from select import select

import database
import httpx2
from helpers import until
from tries.looking import TEST_DATABASE, Enclave, one_value
from tries.mail_worker import look_into_the_mailbox
from tries.mailbox import Mailbox
from tries.report import Report, Step
from tries.small_enclave import HOME, SmallEnclave, small_enclave

from enclave.jobs import JobName

# These addresses are only for examples too. Nobody has one of them
ELSEWHERE, NEW_ADDRESS = "192.0.2.1", "192.0.2.2"
TEN_ADDRESSES = [f"198.51.100.{number}" for number in range(1, 11)]
STRANGERS = [f"203.0.113.{number}" for number in range(11, 211)]
# So many of them get entries of their own in the log
PLACES = 20
QUARTER, HOUR, DAY = timedelta(minutes=15), timedelta(hours=1), timedelta(days=1)
# So long is the request that nobody should take
MUCH = 50 * 1024 * 1024
PIECE = 16 * 1024


def steps() -> list[Step]:
    enclave, mailbox = Enclave(), Mailbox()
    return [
        enclave.remember,
        partial(one_address, mailbox),
        partial(the_whole_account, mailbox),
        partial(very_many_addresses, mailbox),
        enclave.compare,
        partial(look_into_the_mailbox, mailbox),
        look_into_the_database,
    ]


# One address


async def one_address(mailbox: Mailbox, report: Report) -> None:
    async with small_enclave(report, mailbox) as enclave:
        async with enclave.worker.works():
            await enclave.worker.an_email_comes("Enclave is set up")
            await five_wrong_passwords(enclave)
            await everything_right(enclave)
        await longer_locks(enclave)
        await fifty_at_once(enclave)


async def five_wrong_passwords(enclave: SmallEnclave) -> None:
    report, worker = enclave.report, enclave.worker
    report.step(f"Somebody types five wrong passwords, all from the address {HOME}.")
    page_says(report, await enclave.browser(HOME).get("/auth/tries"), 5, QUARTER, "Before the first one")
    page_says(report, await enclave.guess(HOME), 4, QUARTER, "Number 1")
    await worker.an_email_comes("Wrong sign-in", "From: 203[.]0[.]113[.]7")
    for number in (2, 3, 4):
        page_says(report, await enclave.guess(HOME), 5 - number, QUARTER, f"Number {number}")
    await worker.no_email_comes("they are collected, until the last email is 15 minutes old")
    page_says(report, await enclave.guess(HOME), 0, QUARTER, "Number 5")
    await worker.an_email_comes("An address was locked", show_all=True)


async def everything_right(enclave: SmallEnclave) -> None:
    report, worker = enclave.report, enclave.worker
    report.step("Now the owner types everything right, with a new code from the app.")
    code, before = enclave.phone.next_code(), enclave.calculated
    page_says(report, await enclave.sign_in(enclave.browser(HOME), code), 0, QUARTER, f"From {HOME}")
    report.came_out(enclave.calculated == before, "Enclave did not even look at it: nothing was calculated")
    elsewhere = await enclave.sign_in(enclave.browser(ELSEWHERE), code)
    report.answered(elsewhere, "200 done", f"The same code at the same moment, from {ELSEWHERE}: signed in")
    await worker.an_email_comes("New sign-in")
    # The owner is signed in since the setup
    at_home = await enclave.owner.get("/sessions")
    report.answered(at_home, "200", "A lock is only for signing in: who is in already goes on working")
    report.answered(await enclave.owner.post("/auth/logout"), "204", "And can sign out")
    worker.goes_by(QUARTER, "The clock of the worker goes 15 minutes on.")
    await worker.an_email_comes("3 wrong sign-ins")
    await worker.an_email_comes("A locked address tried again")


async def longer_locks(enclave: SmallEnclave) -> None:
    report = enclave.report
    report.step("Each lock is longer than the one before. I make the lock older, so nobody has to wait.")
    for lock, next_lock in ((QUARTER, HOUR), (HOUR, DAY)):
        await database.change(
            f"UPDATE ip_lockout SET last_try_at = last_try_at - interval '{lock}'",
            f"UPDATE ip_lockout SET locked_until = locked_until - interval '{lock}'",
        )
        now = await enclave.browser(HOME).get("/auth/tries")
        page_says(report, now, 5, next_lock, f"{lock} later")
        answers = [await enclave.guess(HOME) for _ in range(5)]
        page_says(report, answers[-1], 0, next_lock, "Five more wrong passwords")


async def fifty_at_once(enclave: SmallEnclave) -> None:
    report = enclave.report
    report.step("Fifty wrong passwords at the same moment, all from one new address.")
    before = enclave.calculated
    answers = await asyncio.gather(*(enclave.guess(NEW_ADDRESS) for _ in range(50)))
    calculated = enclave.calculated - before
    report.came_out(calculated == 5, f"Enclave has calculated {calculated} of them")
    heard = Counter(answer.json()["code"] for answer in answers)
    report.came_out(
        heard["locked"] >= 45 and heard.total() == heard["locked"] + heard["wrong_sign_in"],
        f"{heard['locked']} times the answer was: locked. {heard['wrong_sign_in']} times: wrong sign-in",
    )
    page_says(report, answers[-1], 0, QUARTER, "The last one")


def page_says(report: Report, answer: httpx2.Response, tries_left: int, lock: timedelta, words: str) -> None:
    """Every "no" has two numbers for the page. `lock` is how long the next lock lasts. Without a try left,
    it is this one, and then a few seconds of it can be over."""
    body = answer.json()
    left, seconds = body["tries_left"], timedelta(seconds=body["lock_seconds"])
    if left:
        said, good = f"Tries left: {left}. After that, locked for {seconds}", seconds == lock
    else:
        said, good = f"Locked for {seconds}", lock - timedelta(minutes=1) < seconds <= lock
    report.came_out(good and left == tries_left, f"{words}. The page says: {said}")


# The whole account


async def the_whole_account(mailbox: Mailbox, report: Report) -> None:
    async with small_enclave(report, mailbox) as enclave:
        async with enclave.worker.works():
            await enclave.worker.an_email_comes("Enclave is set up")
            wrong = await ten_wrong_codes(enclave)
            await a_right_code(enclave, wrong)
            await the_way_back(enclave)
        await the_brake(enclave)


async def ten_wrong_codes(enclave: SmallEnclave) -> httpx2.Response:
    """The answer that each of them gets."""
    report, worker = enclave.report, enclave.worker
    report.step("Somebody has the right password, and guesses the code: ten times, from ten addresses.")
    answers = []
    for number, ip in enumerate(TEN_ADDRESSES, start=1):
        answers.append(await enclave.sign_in(enclave.browser(ip), enclave.phone.wrong_code()))
        if number == 1:
            await worker.an_email_comes("Your right password, with a wrong code")
        elif number == 3:
            report.say("The third one in a row fires the tripwire, as in feature 3.")
            await worker.an_email_comes("Somebody has your password")
    report.answered(answers[0], "401 wrong_sign_in", "The answer to the first one")
    same = {(answer.status_code, answer.content) for answer in answers} == {(401, answers[0].content)}
    report.came_out(same, "All ten have heard exactly the same")
    await worker.an_email_comes("Codes from your app are refused", show_all=True)
    return answers[0]


async def a_right_code(enclave: SmallEnclave, wrong: httpx2.Response) -> None:
    report = enclave.report
    report.step("Now the owner types everything right, with a right code from the app.")
    answer = await enclave.sign_in(enclave.browser(), enclave.phone.next_code())
    report.answered(answer, "401 wrong_sign_in", "It is refused too")
    report.came_out(answer.content == wrong.content, "The answer is exactly the same as for a wrong code")
    subject = "Your right password, but codes from the app are refused"
    await enclave.worker.an_email_comes(subject, show_all=True)


async def the_way_back(enclave: SmallEnclave) -> None:
    report, worker = enclave.report, enclave.worker
    report.step("The way back in: a recovery code, and then a new password.")
    owner = enclave.browser(HOME)
    report.answered(await enclave.use_recovery_code(owner), "200 new_password", "The recovery code works")
    await worker.an_email_comes("A recovery code was used")
    report.answered(await enclave.choose_new_password(owner), "200 done", "The new password is saved")
    await worker.an_email_comes("Your password was changed")
    # Still the code of before, because nobody has moved the clock
    again = await enclave.sign_in(enclave.owner, enclave.phone.code())
    report.answered(again, "200 done", "The app works again, and even the refused code: it was not used up")
    await worker.an_email_comes("New sign-in")
    worker.goes_by(QUARTER, "15 minutes later. The other wrong codes still wait.")
    await worker.an_email_comes("Your right password, 7 times with a wrong code")


async def the_brake(enclave: SmallEnclave) -> None:
    report = enclave.report
    report.step("The brake. The owner wants everybody out: three wrong codes on purpose, then a right one.")
    report.answered(await enclave.owner.get("/sessions"), "200", "Before that, somebody is signed in")
    device = enclave.browser(ELSEWHERE)
    for number in (1, 2, 3):
        answer = await enclave.sign_in(device, enclave.phone.wrong_code())
        page_says(report, answer, 5 - number, QUARTER, f"Wrong code number {number}")
    report.answered(await enclave.owner.get("/sessions"), "401 signed_out", "Now everybody is out")
    answer = await enclave.sign_in(device, enclave.phone.next_code())
    report.answered(answer, "200 new_password", "A right code from the same device: the owner gets in")


# Very many addresses


async def very_many_addresses(mailbox: Mailbox, report: Report) -> None:
    async with small_enclave(report, mailbox) as enclave, enclave.worker.works():
        await enclave.worker.an_email_comes("Enclave is set up")
        told = await two_hundred_at_once(enclave)
        await an_hour_later(enclave, told)
        await a_very_long_request(enclave)
        await the_next_night(enclave)


async def two_hundred_at_once(enclave: SmallEnclave) -> int:
    """About so many wrong passwords, an email has come already."""
    report, worker = enclave.report, enclave.worker
    report.step("200 addresses at the same moment, each with one wrong password. This takes a while.")
    # As if the setup was yesterday. Otherwise it has one of the 20 places in the log
    await database.change("UPDATE logged_ip SET own_entry_at = own_entry_at - interval '1 day'")
    async with asyncio.TaskGroup() as flood:
        strangers = [flood.create_task(patiently(partial(enclave.guess, ip))) for ip in STRANGERS]
        no_place_left = "SELECT EXISTS (SELECT FROM audit_event WHERE kind = 'many_addresses')"
        await until(partial(one_value, no_place_left), seconds=60)
        told = await wrong_sign_ins_by_email(enclave)
        await worker.an_email_comes("Very many addresses tried to sign in")

        waiting = sum(not stranger.done() for stranger in strangers)
        report.say(f"{waiting} of them are still trying. In the middle of it, somebody types the right")
        report.say("password with a wrong code, from another address:")
        wrong_code = enclave.phone.wrong_code()
        answer = await patiently(lambda: enclave.sign_in(enclave.browser(ELSEWHERE), wrong_code))
        report.answered(answer, "401 wrong_sign_in", "The same answer as for everybody")
        answered = time.monotonic()
        await worker.an_email_comes("Your right password, with a wrong code")
        report.say(f"  It was there {time.monotonic() - answered:.1f} seconds after the answer.")
    refused = [stranger.result().status_code for stranger in strangers] == [401] * len(STRANGERS)
    report.came_out(refused, "All 200 were refused")

    own = "SELECT count(DISTINCT ip) FROM audit_event WHERE details->>'reason' = 'wrong_password'"
    found = await one_value(own)
    report.came_out(found == PLACES, f"The log has entries of {found} of them")
    report.came_out(await joint_entries() == [1], "And one joint entry for all others")
    right = "SELECT count(*) FROM audit_event WHERE details->>'reason' = 'wrong_code'"
    report.came_out(await one_value(right) == 1, "The try with the right password has an entry of its own")
    return told


async def an_hour_later(enclave: SmallEnclave, told: int) -> None:
    report, worker = enclave.report, enclave.worker
    report.step("One hour later. Nobody has tried again, so the worker writes down the rest.")
    await database.change("UPDATE joint_entry SET told_at = told_at - interval '1 hour'")
    worker.goes_by(HOUR, "I make the last joint entry older, and the clock of the worker goes one hour on.")
    if told < PLACES:
        told += await wrong_sign_ins_by_email(enclave)
    report.came_out(
        told == PLACES, f"These emails are about {told} tries: the ones with entries of their own"
    )
    await worker.an_email_comes(
        "Very many addresses tried to sign in", "This email is about 179 of them, with 179 tries."
    )
    report.came_out(await joint_entries() == [1, 179], "The log has one more joint entry, and not 179")
    counted = await one_value("SELECT sum(tries) FROM login_attempt WHERE result = 'refused'")
    report.came_out(counted == 201, f"Nothing is lost: login_attempt has counted {counted} tries")


async def patiently(ask: Callable[[], Awaitable[httpx2.Response]]) -> httpx2.Response:
    """Who hears "busy" tries again."""
    while True:
        answer = await ask()
        if answer.status_code != 503:
            return answer
        await asyncio.sleep(1)


async def wrong_sign_ins_by_email(enclave: SmallEnclave) -> int:
    """About how many is the next email? That depends on how many were there when the worker looked."""
    email = await enclave.worker.next_email()
    subject = email.subject if email else "none has come"
    found = re.fullmatch(r"(\d+) wrong sign-ins|Wrong sign-in", subject)
    enclave.report.came_out(bool(found), f"An email: {subject}")
    return int(found[1] or 1) if found else 0


async def joint_entries() -> list[int]:
    """About how many addresses each of them is."""
    numbers = "SELECT array_agg((details->>'addresses')::int ORDER BY seq) FROM audit_event"
    return await one_value(f"{numbers} WHERE kind = 'many_addresses'") or []


async def a_very_long_request(enclave: SmallEnclave) -> None:
    report = enclave.report
    report.step(f"A request of {MUCH // 1024**2} MB, from somebody who is not signed in.")
    for says_its_size, words in ((True, "It says its size"), (False, "It does not say its size")):
        answer, sent = send_slowly(enclave.server, says_its_size=says_its_size)
        report.came_out(
            answer == "413 too_large" and sent <= 128 * 1024,
            f"The server has taken {sent // 1024:,} KB of it. {words}. [{answer}]",
        )


def send_slowly(server: str, *, says_its_size: bool) -> tuple[str, int]:
    """One piece after the other, and each time a look if an answer is there. Returns the answer, and how
    much was sent before it came."""
    line = HTTPConnection(server.removeprefix("http://"), timeout=30)
    line.putrequest("POST", "/api/v1/auth/password")
    line.putheader("Content-Type", "application/json")
    if says_its_size:
        line.putheader("Content-Length", str(MUCH))
        piece, end = b" " * PIECE, b""
    else:
        line.putheader("Transfer-Encoding", "chunked")
        piece, end = b"%x\r\n%b\r\n" % (PIECE, b" " * PIECE), b"0\r\n\r\n"
    line.endheaders()
    sent = 0
    while sent < MUCH and not select([line.sock], [], [], 0.05)[0]:
        line.send(piece)
        sent += PIECE
    if sent == MUCH:
        line.send(end)
    answer = line.getresponse()
    code = json.load(answer)["code"]
    line.close()
    return f"{answer.status} {code}", sent


async def the_next_night(enclave: SmallEnclave) -> None:
    report, worker = enclave.report, enclave.worker
    report.step("Every night at 4:00, old tries are deleted. The log keeps its entries for ever.")
    with_entries = (
        "SELECT ip FROM audit_event WHERE details->>'reason' = 'wrong_password' ORDER BY seq LIMIT 2"
    )
    old, younger = await one_value(f"SELECT ARRAY({with_entries})")
    for ip, days in ((old, 91), (younger, 89)):
        report.say(f"I make the try from {ip} {days} days old.")
        await database.change(
            f"UPDATE login_attempt SET starts_at = starts_at - interval '{days} days' WHERE ip = '{ip}'"
        )
    length, runs = (
        await one_value("SELECT count(*) FROM audit_event"),
        await one_value(f"SELECT run FROM timed_job WHERE name = '{JobName.DELETE_OLD_ROWS}'"),
    )
    worker.goes_by(DAY, "The clock of the worker goes one day on.")
    await worker.has_run(JobName.DELETE_OLD_ROWS, runs + 1)
    for ip, days, expected in ((old, 91, 0), (younger, 89, 1)):
        rows = await one_value(f"SELECT count(*) FROM login_attempt WHERE ip = '{ip}'")
        report.came_out(rows == expected, f"{days} days old: {'still there' if rows else 'gone'}")
    entries = await one_value(f"SELECT count(*) FROM audit_event WHERE ip = '{old}'")
    report.came_out(entries == 1, f"The entry about {old} is still in the log")
    now = await one_value("SELECT count(*) FROM audit_event")
    report.came_out(now == length, f"The log had {length} entries before, and has {now} now")


async def look_into_the_database(report: Report) -> None:
    report.step("And look into the test database. It still has the 200 addresses.")
    report.say(
        f'{TEST_DATABASE} "SELECT kind, count(*), count(DISTINCT ip) AS ips FROM audit_event GROUP BY kind"'
    )
    report.say("  The log: 21 addresses with an entry of their own, and 2 joint entries for all others.")
    report.say(
        f'{TEST_DATABASE} "SELECT ip IS NULL AS joint, sum(tries) AS tries FROM login_attempt GROUP BY 1"'
    )
    report.say("  t: the 180 tries from addresses without a place in the log. They share a row.")
