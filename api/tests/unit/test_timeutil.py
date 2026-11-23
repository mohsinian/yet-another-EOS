from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.domain.timeutil import (
    format_utc,
    local_date,
    quarter_of,
    require_aware,
    time_context,
    week_bounds_utc,
    week_start_of,
    weeks_ending,
)

CHICAGO = ZoneInfo("America/Chicago")


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text)


def test_default_app_now_context():
    ctx = time_context(utc("2026-11-11T15:00:00Z"), CHICAGO)
    assert ctx.today == date(2026, 11, 11)
    assert ctx.current_week == date(2026, 11, 9)
    assert ctx.last_closed_week == date(2026, 11, 2)
    assert ctx.current_quarter == "2026-Q4"


@pytest.mark.parametrize(
    ("instant", "week"),
    [
        ("2026-11-09T05:59:59Z", date(2026, 11, 2)),  # Sun Nov 8 23:59:59 CST
        ("2026-11-09T06:00:00Z", date(2026, 11, 9)),  # Mon Nov 9 00:00:00 CST
        ("2026-11-02T05:30:00Z", date(2026, 10, 26)),  # t11: Sun Nov 1 23:30 CST, after DST ended
        ("2026-10-26T04:59:59Z", date(2026, 10, 19)),  # Sun Oct 25 23:59:59 CDT
        ("2026-10-26T05:00:00Z", date(2026, 10, 26)),  # Mon Oct 26 00:00 CDT
    ],
)
def test_week_start_of_respects_company_midnight(instant, week):
    assert week_start_of(utc(instant), CHICAGO) == week


@pytest.mark.parametrize(
    ("week", "start", "end", "hours"),
    [
        (date(2026, 10, 19), "2026-10-19T05:00:00Z", "2026-10-26T05:00:00Z", 168),
        (date(2026, 10, 26), "2026-10-26T05:00:00Z", "2026-11-02T06:00:00Z", 169),  # fall back
        (date(2026, 11, 2), "2026-11-02T06:00:00Z", "2026-11-09T06:00:00Z", 168),
        (date(2027, 3, 8), "2027-03-08T06:00:00Z", "2027-03-15T05:00:00Z", 167),  # spring forward
    ],
)
def test_week_bounds_across_daylight_saving(week, start, end, hours):
    lo, hi = week_bounds_utc(week, CHICAGO)
    assert (lo, hi) == (utc(start), utc(end))
    assert hi - lo == timedelta(hours=hours)


def test_week_bounds_rejects_non_monday():
    with pytest.raises(ValueError):
        week_bounds_utc(date(2026, 11, 10), CHICAGO)


@pytest.mark.parametrize(
    ("instant", "day"),
    [
        ("2026-11-12T05:59:59Z", date(2026, 11, 11)),
        ("2026-11-12T06:00:00Z", date(2026, 11, 12)),
        ("2026-07-01T04:59:59Z", date(2026, 6, 30)),  # summer: UTC-5
    ],
)
def test_local_date(instant, day):
    assert local_date(utc(instant), CHICAGO) == day


def test_weeks_ending_gives_thirteen_mondays_oldest_first():
    weeks = weeks_ending(date(2026, 11, 9), 13)
    assert len(weeks) == 13
    assert weeks[0] == date(2026, 8, 17)
    assert weeks[-1] == date(2026, 11, 9)
    assert all(w.weekday() == 0 for w in weeks)


@pytest.mark.parametrize(
    ("day", "quarter"),
    [
        (date(2026, 9, 30), "2026-Q3"),
        (date(2026, 10, 1), "2026-Q4"),
        (date(2026, 12, 31), "2026-Q4"),
        (date(2027, 1, 1), "2027-Q1"),
    ],
)
def test_quarter_of(day, quarter):
    assert quarter_of(day) == quarter


def test_quarter_flips_at_company_midnight_not_utc_midnight():
    assert time_context(utc("2027-01-01T05:59:59Z"), CHICAGO).current_quarter == "2026-Q4"
    assert time_context(utc("2027-01-01T06:00:00Z"), CHICAGO).current_quarter == "2027-Q1"


def test_naive_datetimes_are_rejected():
    with pytest.raises(ValueError):
        require_aware(datetime(2026, 11, 11, 15, 0))


def test_format_utc():
    assert format_utc(datetime(2026, 11, 11, 15, 0, tzinfo=UTC)) == "2026-11-11T15:00:00Z"
    assert format_utc(datetime(2026, 11, 11, 9, 0, tzinfo=CHICAGO)) == "2026-11-11T15:00:00Z"
