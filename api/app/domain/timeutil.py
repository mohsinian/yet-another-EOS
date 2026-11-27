"""Company-time calendar helpers.

All instants are timezone-aware UTC datetimes. Calendar questions ("which day / week / quarter
is this?") are answered in the company time zone. Week boundaries are computed as *local
midnights* and only then converted to UTC, so a week is 167 or 169 hours long when daylight
saving starts or ends inside it. Local midnight is never skipped or repeated in
America/Chicago (clocks change at 02:00), so the conversion is never ambiguous.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

WEEK = timedelta(days=7)


def require_aware(instant: datetime) -> datetime:
    """Return the instant in UTC; reject naive datetimes (they hide time-zone bugs)."""
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError(f"naive datetime not allowed: {instant!r}")
    return instant.astimezone(UTC)


def local_date(instant: datetime, tz: ZoneInfo) -> date:
    """The calendar date of an instant in company time."""
    return require_aware(instant).astimezone(tz).date()


def monday_of(day: date) -> date:
    """The Monday of the week containing `day`."""
    return day - timedelta(days=day.weekday())


def week_start_of(instant: datetime, tz: ZoneInfo) -> date:
    """The week (named by its Monday, company time) that contains the instant."""
    return monday_of(local_date(instant, tz))


def local_midnight_utc(day: date, tz: ZoneInfo) -> datetime:
    """00:00 company time on `day`, as a UTC instant."""
    return datetime.combine(day, time.min, tzinfo=tz).astimezone(UTC)


def week_bounds_utc(week_start: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    """[start, end) of a week in UTC: Monday 00:00 local up to the next Monday 00:00 local."""
    if week_start.weekday() != 0:
        raise ValueError(f"week_start must be a Monday: {week_start}")
    return local_midnight_utc(week_start, tz), local_midnight_utc(week_start + WEEK, tz)


def weeks_ending(last_week: date, count: int) -> list[date]:
    """`count` consecutive week starts ending with `last_week`, oldest first."""
    if last_week.weekday() != 0:
        raise ValueError(f"last_week must be a Monday: {last_week}")
    return [last_week - WEEK * offset for offset in range(count - 1, -1, -1)]


def quarter_of(day: date) -> str:
    """Calendar quarter label, e.g. 2026-11-11 -> '2026-Q4'."""
    return f"{day.year}-Q{(day.month - 1) // 3 + 1}"


@dataclass(frozen=True, slots=True)
class TimeContext:
    """Everything the app needs to know about "now" in company time."""

    now: datetime  # UTC
    timezone: ZoneInfo
    today: date
    current_week: date  # Monday of the week containing now
    last_closed_week: date  # the full week before the current one
    current_quarter: str


def time_context(now: datetime, tz: ZoneInfo) -> TimeContext:
    now = require_aware(now)
    today = local_date(now, tz)
    current_week = monday_of(today)
    return TimeContext(
        now=now,
        timezone=tz,
        today=today,
        current_week=current_week,
        last_closed_week=current_week - WEEK,
        current_quarter=quarter_of(today),
    )


def format_utc(instant: datetime) -> str:
    """ISO-8601 UTC with a trailing Z, e.g. 2026-11-11T15:00:00Z."""
    return require_aware(instant).isoformat().replace("+00:00", "Z")
