"""The way to the mail server, also on its bad days. What it answers can repeat the address of the owner."""

import asyncio
import traceback
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from fakes.mail_server import Does, FakeMailServer
from helpers import EMAIL
from pydantic import SecretStr

from enclave.alerts import mail
from enclave.alerts.letters import Letter
from enclave.alerts.mail import MailFailed, MailServer

LETTER = Letter(
    "New sign-in", "Somebody signed in.\n\n.A dot, and a \u201csign\u201d.\n", "<7@enclave.invalid>"
)
OTHER = Letter("Test alert", "It works.\n", "<8@enclave.invalid>")


@pytest.fixture
async def server() -> AsyncIterator[FakeMailServer]:
    async with FakeMailServer() as fake:
        yield fake


@pytest.fixture
def way(server: FakeMailServer) -> MailServer:
    return MailServer(SecretStr(f"smtp://127.0.0.1:{server.port}"))


@pytest.fixture
def impatient(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mail, "ANSWER_SECONDS", 0.2)
    monkeypatch.setattr(mail, "GOODBYE_SECONDS", 0.2)


async def test_it_arrives_as_it_was_written(way: MailServer, server: FakeMailServer) -> None:
    async with way.line() as line:
        await line.send(LETTER, EMAIL)
    (email,) = server.received
    assert (email["To"], email["From"]) == (EMAIL, "Enclave <alerts@enclave.invalid>")
    assert (email["Subject"], email["Message-ID"]) == (LETTER.subject, LETTER.message_id)
    # Only text. In a page, a link could hide behind other words
    assert email.get_content_type() == "text/plain"
    assert email.get_content() == LETTER.text
    assert abs(email["Date"].datetime - datetime.now(UTC)) < timedelta(minutes=1)


async def test_many_emails_need_one_connection(way: MailServer, server: FakeMailServer) -> None:
    async with way.line() as line:
        await line.send(LETTER, EMAIL)
        await line.send(OTHER, EMAIL)
    assert server.subjects == [LETTER.subject, OTHER.subject]
    assert server.connections == 1
    assert server.heard == ["EHLO", *["MAIL", "RCPT", "DATA"] * 2, "QUIT"]


async def test_without_an_email_nobody_connects(way: MailServer, server: FakeMailServer) -> None:
    async with way.line():
        pass
    assert server.connections == 0


async def test_an_address_with_other_letters_arrives_too(way: MailServer, server: FakeMailServer) -> None:
    async with way.line() as line:
        await line.send(LETTER, "\u00e4nna@ex\u00e4mple.com")
    assert [email["To"] for email in server.received] == ["\u00e4nna@ex\u00e4mple.com"]


# A bad day


def without_the_address(error: MailFailed) -> tuple[str, int | None, bool]:
    """What the error says. And nothing in it, also not the errors before it, knows the address."""
    assert error.__cause__ is None and error.__context__ is None
    everything = "".join(traceback.format_exception(error)) + repr(error) + repr(vars(error))
    assert EMAIL not in everything and "anna" not in everything
    return error.kind, error.status, error.unreachable


@pytest.mark.usefixtures("impatient")
@pytest.mark.parametrize(
    ("does", "says"),
    [
        (Does.SAYS_NOTHING, ("SMTPConnectTimeoutError", None, True)),
        (Does.IS_BUSY, ("SMTPConnectResponseError", 421, True)),
        (Does.REFUSES_THE_ADDRESS, ("SMTPRecipientsRefused", 550, False)),
        (Does.REFUSES_IT, ("SMTPDataError", 554, False)),
        (Does.HANGS_UP, ("SMTPServerDisconnected", None, False)),
        (Does.TAKES_IT_AND_HANGS_UP, ("SMTPServerDisconnected", None, False)),
        (Does.HOLDS_IT, ("SMTPReadTimeoutError", None, False)),
        (Does.TAKES_IT_AND_SAYS_NOTHING, ("SMTPReadTimeoutError", None, False)),
    ],
)
async def test_what_goes_wrong_is_told_without_the_address(
    does: Does, says: tuple[str, int | None, bool], way: MailServer, server: FakeMailServer
) -> None:
    server.does = does
    async with way.line() as line:
        with pytest.raises(MailFailed) as caught:
            await line.send(LETTER, EMAIL)
        assert without_the_address(caught.value) == says
        # And after that the next one goes out
        server.does = Does.TAKES_IT
        await line.send(OTHER, EMAIL)
    assert server.subjects[-1] == OTHER.subject


async def test_a_server_that_is_off(way: MailServer, server: FakeMailServer) -> None:
    server.shut()
    async with way.line() as line:
        with pytest.raises(MailFailed) as caught:
            await line.send(LETTER, EMAIL)
    assert without_the_address(caught.value) == ("SMTPConnectError", None, True)


@pytest.mark.parametrize("address", ["anna<b>@example.com", "anna,ben@example.com", "anna;ben@example.com"])
async def test_what_is_not_one_address_gets_no_email(
    address: str, way: MailServer, server: FakeMailServer
) -> None:
    """A mail program would read two addresses in it, or another one. The setup refuses them too."""
    async with way.line() as line:
        with pytest.raises(MailFailed) as caught:
            await line.send(LETTER, address)
    kind, status, unreachable = without_the_address(caught.value)
    assert (kind != "", status, unreachable) == (True, None, False)
    assert server.received == []


@pytest.mark.usefixtures("impatient")
async def test_a_server_without_a_goodbye_breaks_nothing(way: MailServer, server: FakeMailServer) -> None:
    server.does = Does.TAKES_IT_WITHOUT_A_GOODBYE
    async with way.line() as line:
        await line.send(LETTER, EMAIL)
    assert server.subjects == [LETTER.subject]


async def test_who_is_stopped_hangs_up_at_once(way: MailServer, server: FakeMailServer) -> None:
    """Without a goodbye: the worker that ends has no time for it."""
    server.does = Does.HOLDS_IT

    async def send() -> None:
        async with way.line() as line:
            await line.send(LETTER, EMAIL)

    sending = asyncio.create_task(send())
    await server.holds_one.wait()
    sending.cancel()
    with pytest.raises(asyncio.CancelledError):
        await sending
    assert "QUIT" not in server.heard
