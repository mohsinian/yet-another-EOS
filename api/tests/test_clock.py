"""The app clock: fixed, anchored to APP_NOW, and shared through app_clock across restarts."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from app.clock import AnchoredClock, FixedClock, load_anchored_clock

APP_NOW = datetime(2026, 11, 11, 15, 0, tzinfo=UTC)
REAL_START = datetime(2026, 11, 1, 9, 0, tzinfo=UTC)


def test_fixed_clock_reads_sets_and_advances() -> None:
    clock = FixedClock(APP_NOW)
    assert clock.now() == APP_NOW

    clock.advance(minutes=6)
    assert clock.now() == APP_NOW + timedelta(minutes=6)

    clock.set(datetime(2026, 1, 1, tzinfo=UTC))
    assert clock.now() == datetime(2026, 1, 1, tzinfo=UTC)


def test_fixed_clock_stores_utc() -> None:
    # 09:00 in Chicago on 2026-11-11 is CST (UTC-6), i.e. 15:00 UTC.
    clock = FixedClock(datetime(2026, 11, 11, 9, 0, tzinfo=ZoneInfo("America/Chicago")))
    assert clock.now() == APP_NOW
    assert clock.now().utcoffset() == timedelta(0)


def test_naive_datetime_is_rejected() -> None:
    with pytest.raises(ValueError):
        FixedClock(datetime(2026, 11, 11, 15, 0))


def test_anchored_clock_ticks_from_app_now() -> None:
    real = {"now": REAL_START}
    clock = AnchoredClock(APP_NOW, real_anchor=REAL_START, real_now=lambda: real["now"])
    assert clock.now() == APP_NOW

    real["now"] = REAL_START + timedelta(minutes=90)
    assert clock.now() == APP_NOW + timedelta(minutes=90)


async def test_restart_reuses_the_stored_anchor(engine: AsyncEngine) -> None:
    first = await load_anchored_clock(engine, APP_NOW, real_now=lambda: REAL_START)
    later = REAL_START + timedelta(hours=2)

    # A restart with the same APP_NOW gets the first anchor, not the new real time.
    second = await load_anchored_clock(engine, APP_NOW, real_now=lambda: later)
    assert second.real_anchor == first.real_anchor == REAL_START
    assert second.now() == APP_NOW + timedelta(hours=2)


async def test_a_different_app_now_starts_a_new_anchor(engine: AsyncEngine) -> None:
    await load_anchored_clock(engine, APP_NOW, real_now=lambda: REAL_START)
    new_app_now = APP_NOW + timedelta(days=7)
    later = REAL_START + timedelta(hours=5)

    clock = await load_anchored_clock(engine, new_app_now, real_now=lambda: later)
    assert clock.real_anchor == later
    assert clock.now() == new_app_now
