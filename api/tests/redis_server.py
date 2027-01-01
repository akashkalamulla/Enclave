"""The Redis for tests. Nothing here can reach the one of the building copy: the number is fixed."""

from urllib.parse import urlsplit

from pydantic import SecretStr

from enclave.config import read_secrets

NUMBER = 1


def address(*, host: str | None = None, port: int | None = None, password: str | None = None) -> SecretStr:
    """The address in the secret file, but always with our number. The rest only for a fake."""
    real = urlsplit(read_secrets("redis_url")["redis_url"].get_secret_value())
    return SecretStr(
        f"redis://:{password or real.password}@{host or real.hostname}:{port or real.port}/{NUMBER}"
    )
