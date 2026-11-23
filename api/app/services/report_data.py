"""Load database rows into the domain's plain data types (`TeamFacts`, `ReportDataset`).

The rules report and meeting summaries run on these, exactly as the unit tests run them on
seed.json, so there is one implementation of every rule.
"""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.report import MeetingFacts, ReportDataset, RockFacts, TeamFacts
from app.domain.rules import Goal, IssueFacts, MeasurableFacts, MilestoneFacts, TodoFacts
from app.models import (
    Company,
    Issue,
    Measurable,
    Meeting,
    MeetingAttendee,
    MeetingRating,
    Milestone,
    Rock,
    Score,
    Team,
    Todo,
)


def goal_of(m: Measurable) -> Goal:
    return Goal(type=m.goal_type, value=m.goal_value, min=m.goal_min, max=m.goal_max)


async def load_team_facts(session: AsyncSession, team_ids: list[str]) -> dict[str, TeamFacts]:
    """Everything the rules need for the given teams, keyed by team id."""
    measurables = (
        await session.scalars(
            select(Measurable)
            .where(Measurable.team_id.in_(team_ids))
            .order_by(Measurable.sort_order, Measurable.id)
        )
    ).all()
    scores: dict[str, dict] = defaultdict(dict)
    for s in await session.scalars(
        select(Score).where(Score.measurable_id.in_([m.id for m in measurables]))
    ):
        scores[s.measurable_id][s.week_start] = s.value

    rocks = (
        await session.scalars(select(Rock).where(Rock.team_id.in_(team_ids)).order_by(Rock.id))
    ).all()
    milestones: dict[str, list[MilestoneFacts]] = defaultdict(list)
    for ms in await session.scalars(
        select(Milestone)
        .where(Milestone.rock_id.in_([r.id for r in rocks]))
        .order_by(Milestone.due_date, Milestone.id)
    ):
        milestones[ms.rock_id].append(MilestoneFacts(id=ms.id, due_date=ms.due_date, done=ms.done))

    issues = (await session.scalars(select(Issue).where(Issue.team_id.in_(team_ids)))).all()
    todos = (await session.scalars(select(Todo).where(Todo.team_id.in_(team_ids)))).all()

    meetings = (
        await session.scalars(
            select(Meeting).where(Meeting.team_id.in_(team_ids)).order_by(Meeting.started_at)
        )
    ).all()
    meeting_ids = [mt.id for mt in meetings]
    attendees: dict[str, list[str]] = defaultdict(list)
    for a in await session.scalars(
        select(MeetingAttendee).where(MeetingAttendee.meeting_id.in_(meeting_ids))
    ):
        attendees[a.meeting_id].append(a.user_id)
    ratings: dict[str, list[int]] = defaultdict(list)
    for r in await session.scalars(
        select(MeetingRating).where(MeetingRating.meeting_id.in_(meeting_ids))
    ):
        ratings[r.meeting_id].append(r.rating)

    return {
        tid: TeamFacts(
            id=tid,
            measurables=[
                MeasurableFacts(id=m.id, goal=goal_of(m), scores=dict(scores[m.id]))
                for m in measurables
                if m.team_id == tid
            ],
            todos=[
                TodoFacts(id=t.id, due_date=t.due_date, done_at=t.done_at, created_at=t.created_at)
                for t in todos
                if t.team_id == tid
            ],
            rocks=[
                RockFacts(id=r.id, quarter=r.quarter, status=r.status, milestones=milestones[r.id])
                for r in rocks
                if r.team_id == tid
            ],
            issues=[
                IssueFacts(
                    id=i.id, priority=i.priority, created_at=i.created_at, solved_at=i.solved_at
                )
                for i in issues
                if i.team_id == tid
            ],
            meetings=[
                MeetingFacts(
                    id=mt.id,
                    started_at=mt.started_at,
                    ended_at=mt.ended_at,
                    attendee_ids=attendees[mt.id],
                    ratings=ratings[mt.id],
                )
                for mt in meetings
                if mt.team_id == tid
            ],
        )
        for tid in team_ids
    }


async def load_report_dataset(session: AsyncSession) -> ReportDataset:
    """The whole (single-company) dataset, teams ordered by name."""
    company = (await session.scalars(select(Company))).one()
    teams = (
        await session.scalars(select(Team).where(Team.company_id == company.id).order_by(Team.name))
    ).all()
    facts = await load_team_facts(session, [t.id for t in teams])
    return ReportDataset(timezone=company.timezone, teams=[facts[t.id] for t in teams])
