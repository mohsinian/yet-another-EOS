"""The app clock: every business timestamp comes from here, never from the DB or the system.

- `FixedClock` is frozen at one instant and moved by hand (tests, the rules report).
- `AnchoredClock` starts at APP_NOW and ticks in real time (the running app).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Protocol

from fastapi import Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


def real_utc_now() -> datetime:
    """Read the real clock. Nothing else in the codebase may do this."""
    return datetime.now(UTC)


def _as_utc(value: datetime, name: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")
    return value.astimezone(UTC)


class Clock(Protocol):
    def now(self) -> datetime:
        """The current app time: always timezone-aware, in UTC."""
        ...


class FixedClock:
    """Frozen at `at`; moves only when a test calls `advance()` or `set()`."""

    def __init__(self, at: datetime) -> None:
        self._now = _as_utc(at, "at")

    def now(self) -> datetime:
        return self._now

    def set(self, at: datetime) -> None:
        self._now = _as_utc(at, "at")

    def advance(self, **delta: float) -> None:
        self._now += timedelta(**delta)


class AnchoredClock:
    """`now() = app_now + (real_now() - real_anchor)`: real time that started at APP_NOW."""

    def __init__(
        self,
        app_now: datetime,
        real_anchor: datetime,
        real_now: Callable[[], datetime] = real_utc_now,
    ) -> None:
        self.app_now = _as_utc(app_now, "app_now")
        self.real_anchor = _as_utc(real_anchor, "real_anchor")
        self._real_now = real_now

    def now(self) -> datetime:
        return self.app_now + (_as_utc(self._real_now(), "real_now()") - self.real_anchor)


async def load_anchored_clock(
    engine: AsyncEngine,
    app_now: datetime,
    real_now: Callable[[], datetime] = real_utc_now,
) -> AnchoredClock:
    """Get the shared anchor for `app_now`, creating it on first boot.

    Restarts and extra processes pass the same APP_NOW and get the same anchor, so the app
    clock keeps ticking across restarts. A different APP_NOW starts a new anchor.
    """
    app_now = _as_utc(app_now, "app_now")
    async with engine.connect() as connection, connection.begin():
        await connection.execute(
            text(
                "INSERT INTO app_clock (app_now, real_anchor) VALUES (:app_now, :real_now) "
                "ON CONFLICT (app_now) DO NOTHING"
            ),
            {"app_now": app_now, "real_now": _as_utc(real_now(), "real_now()")},
        )
        real_anchor = await connection.scalar(
            text("SELECT real_anchor FROM app_clock WHERE app_now = :app_now"), {"app_now": app_now}
        )
    if real_anchor is None:
        raise RuntimeError(
            f"the app_clock anchor for {app_now.isoformat()} disappeared while loading it"
        )
    return AnchoredClock(app_now, real_anchor, real_now)


def get_clock(request: Request) -> Clock:
    """FastAPI dependency: the clock the running app was created with."""
    return request.app.state.clock
