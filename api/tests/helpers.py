"""Helpers that many tests share. They call the server directly, without a network."""

from typing import Any, Protocol

import httpx2
from fastapi import FastAPI
from pydantic import SecretStr

from enclave.config import ServerSettings

EMAIL = "anna@example.com"
PASSWORD = "only a test password"

# The last two are six digits too, but Arabic ones and wide ones: str.isdigit() and \d would take them
NO_APP_CODES = [
    "",
    "12345",
    "1234567",
    "12a456",
    "123456\n",
    "\u0661\u0662\u0663\u0664\u0665\u0666",
    "\uff11\uff12\uff13\uff14\uff15\uff16",
]


class Sql(Protocol):
    """Runs one command past the server, with the strong role, and saves it."""

    async def __call__(self, command: str, **values: object) -> list[Any]: ...


# Nobody answers at these addresses. Tests that need the database are in tests/integration
SETTINGS = ServerSettings(
    enclave_env="prod",
    enclave_version="0.1.0",
    db_app_url=SecretStr("postgresql+asyncpg://nobody:nothing@127.0.0.1:1/enclave_test"),
    # 32 zero bytes in base64
    server_master_key=SecretStr("A" * 43 + "="),
    redis_url=SecretStr("redis://:nothing@127.0.0.1:1/1"),
    public_origin="http://enclave.test",
)


def _client(app: FastAPI) -> httpx2.AsyncClient:
    return httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://enclave.test")


async def get(app: FastAPI, url: str) -> httpx2.Response:
    async with _client(app) as client:
        return await client.get(url)


async def post(app: FastAPI, url: str, body: object) -> httpx2.Response:
    async with _client(app) as client:
        return await client.post(url, json=body)
