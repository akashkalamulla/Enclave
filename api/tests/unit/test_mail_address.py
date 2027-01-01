"""What counts as one email address. The setup and the emails ask the same function."""

import string
from contextlib import suppress

import pytest
from fakes.mail_server import FakeMailServer
from helpers import PASSWORD
from pydantic import SecretStr, ValidationError

from enclave.alerts.letters import Letter
from enclave.alerts.mail import MailFailed, MailServer
from enclave.auth.setup import NewOwner
from enclave.mail_address import is_one_address

LETTER = Letter("Test alert", "It works.\n", "<7@enclave.invalid>")

PLACES = ["{}anna@example.com", "an{}na@example.com", "anna{}@example.com"]
PLACES += ["anna@{}example.com", "anna@exam{}ple.com", "anna@example.com{}"]
SIGNS = [*string.punctuation, "..", "\u00e4", "\u200b", "\u202e", "=?utf-8?q?ben?="]
ODD_ADDRESSES = [place.format(sign) for sign in SIGNS for place in PLACES]


@pytest.mark.parametrize(
    "address",
    [
        "anna@example.com",
        "Anna.B+vault@mail.example.com",
        "o'neil@example.com",
        "\u00e4nna@ex\u00e4mple.com",
        "anna@example",
    ],
)
def test_one_address(address: str) -> None:
    assert is_one_address(address)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "anna",
        # Two addresses, or one and the beginning of the next
        "anna,ben@example.com",
        "anna@example,com",
        "anna@example.com,",
        "anna;ben@example.com",
        "anna@example.com;",
        # One address, but not this text
        "<anna@example.com>",
        "mailto:anna@example.com",
        "anna(ben)@example.com",
        "=?utf-8?q?ben?=@example.com",
        "anna@example..com",
        # A line break could add a line to an email
        "anna@example.com\r\nBcc: ben@example.com",
        "anna@example.com\n",
        "anna@example.com\u2028",
        # Signs that nobody sees. They come along when somebody copies the address
        "an\u200bna@example.com",
        "anna@example.com\ufeff",
        "\u202eanna@example.com",
        # Half a letter
        "anna\ud800@example.com",
        # Python itself breaks on these
        "(anna@example.com):",
        " :",
    ],
)
def test_not_one_address(text: str) -> None:
    assert not is_one_address(text)


def the_setup_takes(address: str) -> bool:
    try:
        return NewOwner(email=address, password=SecretStr(PASSWORD)).email == address
    except ValidationError:
        return False


async def test_the_setup_takes_exactly_the_addresses_that_emails_go_out_to() -> None:
    """Otherwise the owner never gets an alert, and nothing tells them why."""
    async with FakeMailServer() as server:
        async with MailServer(SecretStr(f"smtp://127.0.0.1:{server.port}")).line() as line:
            for address in ODD_ADDRESSES:
                with suppress(MailFailed):
                    await line.send(LETTER, address)
        taken = [address for address in ODD_ADDRESSES if the_setup_takes(address)]
        assert taken == server.sent_to
    # The list has enough of both kinds
    assert 50 < len(taken) < len(ODD_ADDRESSES) - 50
