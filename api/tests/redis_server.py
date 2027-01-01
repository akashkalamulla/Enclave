"""The Redis for tests. Nothing here can reach the one of the building copy: the number is fixed."""

from urllib.parse import urlsplit

from helpers import until
from pydantic import SecretStr
from redis.asyncio import Redis

from enclave.config import read_secrets

NUMBER = 1
# What the open pages hear. Redis does not separate this by the number, so the number stands in the name
LINE = f"enclave-live-{NUMBER}"


def address(*, host: str | None = None, port: int | None = None, password: str | None = None) -> SecretStr:
    """The address in the secret file, but always with our number. The rest only for a fake."""
    real = urlsplit(read_secrets("redis_url")["redis_url"].get_secret_value())
    return SecretStr(
        f"redis://:{password or real.password}@{host or real.hostname}:{port or real.port}/{NUMBER}"
    )


async def until_listeners(client: Redis, number: int) -> None:
    """Wait until so many hear the line. Redis still counts a dead one for a moment."""

    async def are_there() -> bool:
        ((_, found),) = await client.pubsub_numsub(LINE)
        return int(found) == number

    await until(are_there)
