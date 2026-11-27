"""The business rules from section 2.6 of the brief, as pure functions.

Numbers are `Decimal` (never float) and rounding is always half up:
12.5% -> 13%, 8.25 -> 8.3. Python's built-in `round()` rounds half to even and works on
binary floats (round(8.25, 1) == 8.2), so it is never used here.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from typing import Literal
from zoneinfo import ZoneInfo

from app.domain.timeutil import WEEK, week_bounds_utc, week_start_of

GoalType = Literal["at_least", "at_most", "between", "exactly"]
MeasurableStatus = Literal["on_track", "off_track", "pending"]
RockStatus = Literal["on_track", "off_track", "complete"]

TODO_COMPLETION_TARGET = Fraction(9, 10)  # 90%; exactly 90% meets the target


# ---------------------------------------------------------------------------- rounding


def percent_half_up(numerator: int, denominator: int) -> int:
    """Whole percent of numerator/denominator, rounded half up (exact integer arithmetic)."""
    if denominator <= 0:
        raise ValueError("denominator must be positive")
    return (200 * numerator + denominator) // (2 * denominator)


def one_decimal_half_up(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


# ------------------------------------------------------------------ measurable status


@dataclass(frozen=True, slots=True)
class Goal:
    type: GoalType
    value: Decimal | None = None  # at_least / at_most / exactly
    min: Decimal | None = None  # between
    max: Decimal | None = None  # between


def goal_met(goal: Goal, score: Decimal) -> bool:
    """Boundaries are on track: 10 meets "at least 10", 2 and 4 meet "between 2 and 4"."""
    match goal.type:
        case "at_least":
            return score >= _required(goal.value)
        case "at_most":
            return score <= _required(goal.value)
        case "exactly":
            return score == _required(goal.value)
        case "between":
            return _required(goal.min) <= score <= _required(goal.max)
    raise ValueError(f"unknown goal type: {goal.type}")


def measurable_status(
    goal: Goal, score: Decimal | None, week_start: date, current_week: date
) -> MeasurableStatus:
    """Status of one Scorecard cell.

    A missing score is `pending` while the week is still open (the current week) and
    `off_track` once the week has closed.
    """
    if score is None:
        return "pending" if week_start >= current_week else "off_track"
    return "on_track" if goal_met(goal, score) else "off_track"


# --------------------------------------------------------------------------- To-Dos


@dataclass(frozen=True, slots=True)
class TodoFacts:
    id: str
    due_date: date
    done_at: datetime | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class Completion:
    due: int
    done: int
    rate_percent: int
    meets_target: bool


def todo_completion(
    todos: Iterable[TodoFacts], week_start: date, tz: ZoneInfo
) -> Completion | None:
    """To-Dos done by the end of the week / To-Dos due that week. None when nothing is due.

    "Done by the end of the week" means done before the next Monday 00:00 company time, so a
    To-Do finished after its due week counts as not done.
    """
    _, week_end = week_bounds_utc(week_start, tz)
    due = [t for t in todos if week_start <= t.due_date < week_start + WEEK]
    if not due:
        return None
    done = sum(1 for t in due if t.done_at is not None and t.done_at < week_end)
    return Completion(
        due=len(due),
        done=done,
        rate_percent=percent_half_up(done, len(due)),
        meets_target=Fraction(done, len(due)) >= TODO_COMPLETION_TARGET,
    )


def is_overdue(todo: TodoFacts, today: date) -> bool:
    """Not done and due before today (a To-Do due today is not overdue)."""
    return todo.done_at is None and todo.due_date < today


# ---------------------------------------------------------------------------- Rocks


@dataclass(frozen=True, slots=True)
class MilestoneFacts:
    id: str
    due_date: date
    done: bool


def rock_status(
    set_status: RockStatus, milestones: Sequence[MilestoneFacts], today: date
) -> RockStatus:
    """Complete wins; then the owner-set off-track; then any unfinished Milestone past due.

    A Milestone due today is not past due.
    """
    if set_status == "complete":
        return "complete"
    if set_status == "off_track":
        return "off_track"
    if any(not m.done and m.due_date < today for m in milestones):
        return "off_track"
    return "on_track"


def rock_progress(set_status: RockStatus, milestones: Sequence[MilestoneFacts]) -> int:
    """Completed Milestones / all Milestones as a whole percent.

    Without Milestones: 0%, or 100% once the Rock is complete.
    """
    if not milestones:
        return 100 if set_status == "complete" else 0
    return percent_half_up(sum(1 for m in milestones if m.done), len(milestones))


# --------------------------------------------------------------------------- Issues


@dataclass(frozen=True, slots=True)
class IssueFacts:
    id: str
    priority: int | None
    created_at: datetime
    solved_at: datetime | None


def issue_order_key(issue: IssueFacts) -> tuple[bool, int, datetime, str]:
    """Priority 5 first down to 1, no priority last; oldest first within a priority."""
    return (issue.priority is None, -(issue.priority or 0), issue.created_at, issue.id)


def order_issues(issues: Iterable[IssueFacts]) -> list[IssueFacts]:
    return sorted(issues, key=issue_order_key)


# ------------------------------------------------------------------------- Meetings


def meeting_rating(ratings: Iterable[int]) -> Decimal | None:
    """Average of submitted ratings to one decimal, half up; None when no one rated."""
    values = list(ratings)
    if not values:
        return None
    return one_decimal_half_up(Decimal(sum(values)) / Decimal(len(values)))


def meeting_scorecard_week(started_at: datetime, tz: ZoneInfo) -> date:
    """The week a meeting reviews: the last closed week at the moment it started."""
    return week_start_of(started_at, tz) - WEEK


def in_window(instant: datetime | None, start: datetime, end: datetime) -> bool:
    """Whether an instant falls inside a meeting, both ends inclusive."""
    return instant is not None and start <= instant <= end


@dataclass(frozen=True, slots=True)
class MeasurableFacts:
    id: str
    goal: Goal
    scores: dict[date, Decimal]  # week_start -> value


@dataclass(frozen=True, slots=True)
class MeetingSummary:
    scorecard_week: date
    measurable_status: dict[str, MeasurableStatus]
    issues_solved: list[str]
    todos_created: list[str]
    attendee_ids: list[str]
    rating: Decimal | None


def meeting_summary(
    *,
    started_at: datetime,
    ended_at: datetime,
    tz: ZoneInfo,
    measurables: Sequence[MeasurableFacts],
    issues: Iterable[IssueFacts],
    todos: Iterable[TodoFacts],
    attendee_ids: Iterable[str],
    ratings: Iterable[int],
) -> MeetingSummary:
    """What an ended meeting reviewed and produced. Id lists are sorted as plain strings."""
    week = meeting_scorecard_week(started_at, tz)
    current_week_at_start = week + WEEK
    return MeetingSummary(
        scorecard_week=week,
        measurable_status={
            m.id: measurable_status(m.goal, m.scores.get(week), week, current_week_at_start)
            for m in measurables
        },
        issues_solved=sorted(i.id for i in issues if in_window(i.solved_at, started_at, ended_at)),
        todos_created=sorted(t.id for t in todos if in_window(t.created_at, started_at, ended_at)),
        attendee_ids=sorted(attendee_ids),
        rating=meeting_rating(ratings),
    )


def _required(value: Decimal | None) -> Decimal:
    if value is None:
        raise ValueError("goal is missing a bound")
    return value
