"""Plain helpers shared by test modules (fixtures live in conftest.py files)."""

from __future__ import annotations

import httpx


def assert_error(response: httpx.Response, status: int, code: str) -> None:
    """The response is an error with this status and error code (the standard envelope)."""
    assert response.status_code == status, response.text
    assert response.json()["error"]["code"] == code, response.text
