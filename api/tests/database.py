"""The test database. Nothing here can reach another one: the name is fixed."""

from pydantic import SecretStr
from sqlalchemy import make_url

from enclave.config import read_secrets

NAME = "enclave_test"


def address(secret: str, *, host: str | None = None, port: int | None = None) -> SecretStr:
    """The address in this secret file, but always in the test database. Host and port only for a fake."""
    url = make_url(read_secrets(secret)[secret].get_secret_value())
    url = url.set(database=NAME, host=host or url.host, port=port or url.port)
    return SecretStr(url.render_as_string(hide_password=False))
