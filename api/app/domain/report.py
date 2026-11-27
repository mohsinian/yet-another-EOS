"""The rules report: every computed value from section 2.6, as JSON-ready data.

The input is a plain snapshot of the data (`ReportDataset`), so the same function runs on the
seed file in unit tests and on the database in the `rules-report` command.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.domain.rules import (
    Completion,
    IssueFacts,
    MeasurableFacts,
    MilestoneFacts,
    RockStatus,
    TodoFacts,
    is_overdue,
    measurable_status,
    meeting_summary,
    order_issues,
    rock_progress,
    rock_status,
    todo_completion,
)
from app.domain.timeutil import format_utc, time_context, weeks_ending

SCORECARD_WEEKS = 13


@dataclass(frozen=True, slots=True)
class RockFacts:
    id: str
    quarter: str
    status: RockStatus  # owner-set status
    milestones: list[MilestoneFacts] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class MeetingFacts:
    id: str
    started_at: datetime
    ended_at: datetime | None
    attendee_ids: list[str]
    ratings: list[int]


@dataclass(frozen=True, slots=True)
class TeamFacts:
    id: str
    measurables: list[MeasurableFacts]  # in Scorecard order
    todos: list[TodoFacts]
    rocks: list[RockFacts]
    issues: list[IssueFacts]
    meetings: list[MeetingFacts]


@dataclass(frozen=True, slots=True)
class ReportDataset:
    timezone: str
    teams: list[TeamFacts]  # in display order


def build_rules_report(data: ReportDataset, now: datetime) -> dict[str, Any]:
    tz = ZoneInfo(data.timezone)
    ctx = time_context(now, tz)
    weeks = weeks_ending(ctx.current_week, SCORECARD_WEEKS)
    teams: dict[str, Any] = {}

    for team in data.teams:
        teams[team.id] = {
            "measurable_status": {
                m.id: {
                    _iso(week): measurable_status(
                        m.goal, m.scores.get(week), week, ctx.current_week
                    )
                    for week in weeks
                }
                for m in team.measurables
            },
            "todo_completion": {
                _iso(week): _completion_json(todo_completion(team.todos, week, tz))
                for week in weeks
            },
            "overdue_todos": sorted(t.id for t in team.todos if is_overdue(t, ctx.today)),
            "rocks": {
                rock.id: {
                    "status": rock_status(rock.status, rock.milestones, ctx.today),
                    "progress_percent": rock_progress(rock.status, rock.milestones),
                }
                for rock in team.rocks
                if rock.quarter == ctx.current_quarter
            },
            "issue_order": [
                i.id for i in order_issues(i for i in team.issues if i.solved_at is None)
            ],
            "meetings": {
                meeting.id: _meeting_json(meeting, team, tz)
                for meeting in team.meetings
                if meeting.ended_at is not None
            },
        }

    return {"now": format_utc(ctx.now), "teams": teams}


def _meeting_json(meeting: MeetingFacts, team: TeamFacts, tz: ZoneInfo) -> dict[str, Any]:
    assert meeting.ended_at is not None
    summary = meeting_summary(
        started_at=meeting.started_at,
        ended_at=meeting.ended_at,
        tz=tz,
        measurables=team.measurables,
        issues=team.issues,
        todos=team.todos,
        attendee_ids=meeting.attendee_ids,
        ratings=meeting.ratings,
    )
    return {
        "scorecard_week": _iso(summary.scorecard_week),
        "measurable_status": summary.measurable_status,
        "issues_solved": summary.issues_solved,
        "todos_created": summary.todos_created,
        "attendee_ids": summary.attendee_ids,
        "rating": None if summary.rating is None else float(summary.rating),
    }


def _completion_json(completion: Completion | None) -> dict[str, Any] | None:
    if completion is None:
        return None
    return {
        "due": completion.due,
        "done": completion.done,
        "rate_percent": completion.rate_percent,
        "meets_target": completion.meets_target,
    }


def _iso(day: date) -> str:
    return day.isoformat()
