"""GET /api/health: 200 with the app clock, 503 when the database cannot be reached."""

from datetime import UTC, datetime

import httpx
from asgi_lifespan import LifespanManager

from app.clock import FixedClock
from app.config import Settings
from app.main import create_app


async def test_health_reports_ok_and_the_app_clock(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "now": "2026-11-11T15:00:00Z"}


async def test_health_is_503_when_the_database_is_unreachable() -> None:
    # Nothing listens on port 1, so the first query cannot connect.
    app = create_app(
        Settings(database_url="postgresql+asyncpg://eos:eos@127.0.0.1:1/eos", app_clock="fixed"),
        clock=FixedClock(datetime(2026, 11, 11, 15, 0, tzinfo=UTC)),
    )
    async with (
        LifespanManager(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        response = await client.get("/api/health")

    assert response.status_code == 503
    assert response.json() == {
        "error": {"code": "unavailable", "message": "Database unreachable", "details": None}
    }
