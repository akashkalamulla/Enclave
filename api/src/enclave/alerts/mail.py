"""The way to the mail server. What it answers can repeat the address of the owner, so that stays in here."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime
from email.message import EmailMessage
from urllib.parse import urlsplit

from aiosmtplib import SMTP, SMTPConnectError, SMTPRecipientsRefused, SMTPResponseException
from pydantic import SecretStr

from enclave.alerts.letters import Letter
from enclave.mail_address import is_one_address

# For each single answer of the mail server
ANSWER_SECONDS = 10
GOODBYE_SECONDS = 2

# A name that nobody can own. A real mail account wants an address of its own here: feature 18
_OUR_NAME = "enclave.invalid"


class MailFailed(Exception):
    """This email did not get out, or nobody knows if it did. It says only what may stand in the log."""

    def __init__(self, kind: str, status: int | None, *, unreachable: bool) -> None:
        super().__init__(kind, status)
        self.kind = kind
        # The number that the mail server answered, if it did
        self.status = status
        # There was not even a connection, so the next email would fail too
        self.unreachable = unreachable


class MailLine:
    """A connection to the mail server. It begins with the first email, and again after one that broke it."""

    def __init__(self, smtp: SMTP) -> None:
        self._smtp = smtp

    async def send(self, letter: Letter, to: str) -> None:
        """Raises only MailFailed. After that, the next email can still go out."""
        if failed := await self._try(letter, to):
            # Here and not in the `except` below: there, it would carry the first error with it
            raise failed

    async def _try(self, letter: Letter, to: str) -> MailFailed | None:
        try:
            message = _message(letter, to)
            if not self._smtp.is_connected:
                await self._smtp.connect()
            await self._smtp.send_message(message)
        except Exception as error:
            unreachable = isinstance(error, SMTPConnectError)
            return MailFailed(type(error).__name__, _status(error), unreachable=unreachable)
        return None


class MailServer:
    def __init__(self, smtp_url: SecretStr) -> None:
        address = urlsplit(smtp_url.get_secret_value())
        self._host, self._port = address.hostname, address.port

    @asynccontextmanager
    async def line(self) -> AsyncIterator[MailLine]:
        """For all emails of one run."""
        smtp = SMTP(
            hostname=self._host,
            port=self._port,
            timeout=ANSWER_SECONDS,
            # Without it, the library looks up the name of this computer and says it to the mail server
            local_hostname=_OUR_NAME,
            start_tls=False,
        )
        try:
            yield MailLine(smtp)
            if smtp.is_connected:
                # All emails are out already, so it does not matter how this ends
                with suppress(Exception):
                    await smtp.quit(timeout=GOODBYE_SECONDS)
        finally:
            smtp.close()


def _message(letter: Letter, to: str) -> EmailMessage:
    if not is_one_address(to):
        # The setup refuses it too. But if it stands in the database anyway, a stranger could get the alerts
        raise ValueError("not one email address")
    message = EmailMessage()
    message["From"] = f"Enclave <alerts@{_OUR_NAME}>"
    message["To"] = to
    message["Subject"] = letter.subject
    message["Date"] = datetime.now(UTC)
    message["Message-ID"] = letter.message_id
    message.set_content(letter.text)
    return message


def _status(error: Exception) -> int | None:
    if isinstance(error, SMTPRecipientsRefused):
        # We send to one address only
        error = error.recipients[0]
    return error.code if isinstance(error, SMTPResponseException) else None
