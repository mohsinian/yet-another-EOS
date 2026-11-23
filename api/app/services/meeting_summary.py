"""Frozen meeting summaries.

When a meeting ends, its summary is computed once and stored in `meetings.summary` (JSONB),
with names and titles copied in. Reads return the stored copy, so editing a score, renaming a
Measurable or reassigning a To-Do later can't change what an ended meeting recorded.
"""

from __future__ import annotations

from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.rules import meeting_summary
from app.domain.timeutil import format_utc
from app.models import Company, Issue, Measurable, Meeting, MeetingRating, Team, Todo, User
from app.services.report_data import load_team_facts


async def compute_summary(session: AsyncSession, meeting: Meeting) -> dict[str, Any]:
    """The summary of an ended meeting as JSON-ready data."""
    if meeting.ended_at is None:
        raise ValueError(f"meeting {meeting.id} has not ended")
    team = await session.get(Team, meeting.team_id)
    assert team is not None
    company = await session.get(Company, team.company_id)
    assert company is not None
    facts = (await load_team_facts(session, [team.id]))[team.id]
    this_meeting = next(m for m in facts.meetings if m.id == meeting.id)

    summary = meeting_summary(
        started_at=meeting.started_at,
        ended_at=meeting.ended_at,
        tz=ZoneInfo(company.timezone),
        measurables=facts.measurables,
        issues=facts.issues,
        todos=facts.todos,
        attendee_ids=this_meeting.attendee_ids,
        ratings=this_meeting.ratings,
    )

    users = {u.id: u for u in await session.scalars(select(User))}
    measurables = {
        m.id: m
        for m in await session.scalars(select(Measurable).where(Measurable.team_id == team.id))
    }
    issues = {
        i.id: i
        for i in await session.scalars(select(Issue).where(Issue.id.in_(summary.issues_solved)))
    }
    todos = {
        t.id: t
        for t in await session.scalars(select(Todo).where(Todo.id.in_(summary.todos_created)))
    }
    ratings = (
        await session.scalars(select(MeetingRating).where(MeetingRating.meeting_id == meeting.id))
    ).all()
    week_scores = {m.id: m.scores.get(summary.scorecard_week) for m in facts.measurables}

    def person(user_id: str) -> dict[str, str]:
        return {"id": user_id, "name": users[user_id].name}

    return {
        "meeting_id": meeting.id,
        "team_id": team.id,
        "started_at": format_utc(meeting.started_at),
        "ended_at": format_utc(meeting.ended_at),
        "facilitator": person(meeting.facilitator_id),
        "scorecard_week": summary.scorecard_week.isoformat(),
        "measurables": [
            {
                "id": mid,
                "name": measurables[mid].name,
                "unit": measurables[mid].unit,
                "owner": person(measurables[mid].owner_id),
                "value": None if week_scores[mid] is None else float(week_scores[mid]),
                "status": status,
            }
            for mid, status in summary.measurable_status.items()
        ],
        "issues_solved": [
            {
                "id": iid,
                "title": issues[iid].title,
                "resolution_note": issues[iid].resolution_note,
                "solved_at": format_utc(issues[iid].solved_at),
            }
            for iid in summary.issues_solved
        ],
        "todos_created": [
            {
                "id": tid,
                "title": todos[tid].title,
                "owner": person(todos[tid].owner_id),
                "due_date": todos[tid].due_date.isoformat(),
            }
            for tid in summary.todos_created
        ],
        "attendees": [
            {"id": uid, "name": users[uid].name, "role": users[uid].role}
            for uid in summary.attendee_ids
        ],
        "ratings": sorted(
            (
                {"user_id": r.user_id, "name": users[r.user_id].name, "rating": r.rating}
                for r in ratings
            ),
            key=lambda r: r["user_id"],
        ),
        "rating": None if summary.rating is None else float(summary.rating),
    }


async def freeze_missing_summaries(session: AsyncSession) -> int:
    """Store a summary for each ended meeting that has none (the seeded ones); returns the count."""
    meetings = (
        await session.scalars(
            select(Meeting).where(Meeting.ended_at.is_not(None), Meeting.summary.is_(None))
        )
    ).all()
    for meeting in meetings:
        meeting.summary = await compute_summary(session, meeting)
    await session.flush()
    return len(meetings)
