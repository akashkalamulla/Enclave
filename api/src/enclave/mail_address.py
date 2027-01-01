"""What counts as one email address. The setup asks here too, so it takes none that gets no email."""

from email.message import EmailMessage


def is_one_address(text: str) -> bool:
    """Would a mail program send to exactly this text, and to nobody else?

    It reads two addresses in "a,b@example.com", and another one than the text in "<a@example.com>".
    """
    if not text.isprintable():
        # A line break could add a line to an email. And nobody sees the signs without a width
        return False
    email = EmailMessage()
    try:
        email["To"] = text
        addresses = email["To"].addresses
    except Exception:
        # Python's own reader breaks on some nonsense, like "(a@example.com):"
        return False
    return [address.addr_spec for address in addresses] == [text] and addresses[0].domain != ""
