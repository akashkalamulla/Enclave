"""Helpers that many tests share. They call the server directly, without a network."""

import httpx2
from fastapi import FastAPI

from enclave.config import Settings

SETTINGS = Settings(enclave_env="prod", enclave_version="0.1.0")


def _client(app: FastAPI) -> httpx2.AsyncClient:
    return httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://enclave.test")


async def get(app: FastAPI, url: str) -> httpx2.Response:
    async with _client(app) as client:
        return await client.get(url)


async def post(app: FastAPI, url: str, body: object) -> httpx2.Response:
    async with _client(app) as client:
        return await client.post(url, json=body)
