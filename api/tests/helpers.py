"""Helpers that many tests share. They call the server directly, without a network."""

import httpx2
from fastapi import FastAPI


def _client(app: FastAPI) -> httpx2.AsyncClient:
    return httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://enclave.test")


async def get(app: FastAPI, url: str) -> httpx2.Response:
    async with _client(app) as client:
        return await client.get(url)


async def post(app: FastAPI, url: str, body: object) -> httpx2.Response:
    async with _client(app) as client:
        return await client.post(url, json=body)
