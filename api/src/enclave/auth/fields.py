"""What somebody may type. Everything has a longest length, so that no text keeps the server busy."""

from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, SecretStr, StringConstraints

from enclave.ip import counted_ip
from enclave.mail_address import is_one_address


class Input(BaseModel):
    """The body of a request. A field with an unknown name is refused."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


def _one_address(text: str) -> str:
    if not is_one_address(text):
        raise ValueError("no email can go out to this")
    return text


# For the setup. No spaces and no control signs: a line break could later add a line to an email
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, max_length=254, pattern=r"^[^@\s\x00-\x1f\x7f]+@[^@\s\x00-\x1f\x7f]+$"
    ),
    AfterValidator(_one_address),
    Field(repr=False),
]


def _whole_letters(text: SecretStr) -> SecretStr:
    try:
        text.get_secret_value().encode()
    except UnicodeEncodeError:
        # "from None": the first error holds the text
        raise ValueError("half a letter") from None
    return text


# For signing in: only compared with the owner's, so it has no other rule
TypedEmail = Annotated[str, StringConstraints(max_length=254), Field(repr=False)]
TypedPassword = Annotated[SecretStr, Field(max_length=200), AfterValidator(_whole_letters)]

NewPassword = Annotated[SecretStr, Field(min_length=12, max_length=200), AfterValidator(_whole_letters)]


def _form_that_counts(text: str) -> str:
    counted = counted_ip(text)
    if counted is None:
        raise ValueError("no IP address")
    return counted


# It becomes the form in which it stands in the log. So each address of a network finds the whole network
TypedIp = Annotated[str, StringConstraints(max_length=50), AfterValidator(_form_that_counts)]

# [0-9] and not \d: that one also takes the digits of other alphabets
AppCode = Annotated[
    str, StringConstraints(min_length=6, max_length=6, pattern=r"^[0-9]{6}$"), Field(repr=False)
]
