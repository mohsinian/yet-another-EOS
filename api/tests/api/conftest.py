"""API test helpers: one signed-in client per user, and a check for the error envelope."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable

import httpx
import pytest
from fastapi import FastAPI

ClientFactory = Callable[[str | None], Awaitable[httpx.AsyncClient]]


@pytest.fixture
async def client_as(app: FastAPI) -> AsyncIterator[ClientFactory]:
    """`await client_as("u2")` -> a client signed in as u2, with its own cookie jar.

    `await client_as(None)` -> a client with no session. Clients for different users can be
    used side by side (e.g. two people clicking at the same time).
    """
    clients: list[httpx.AsyncClient] = []

    async def make(user_id: str | None) -> httpx.AsyncClient:
        client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        )
        clients.append(client)
        if user_id is not None:
            response = await client.post("/api/auth/login", json={"user_id": user_id})
            assert response.status_code == 200, response.text
        return client

    yield make
    for client in clients:
        await client.aclose()


def assert_error(response: httpx.Response, status: int, code: str) -> None:
    """The response is an error with this status and error code (the standard envelope)."""
    assert response.status_code == status, response.text
    assert response.json()["error"]["code"] == code, response.text
