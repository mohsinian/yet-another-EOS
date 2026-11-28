"""Rocks for the current quarter, with their Milestones, and "Make it an Issue" (spec 7a)."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.rules import MilestoneFacts, rock_progress, rock_status
from app.errors import NotFound, ValidationFailed
from app.models import Issue, Milestone, Rock, Team, User
from app.schemas.common import UserRef
from app.schemas.issues import Issue as IssueOut
from app.schemas.rocks import Milestone as MilestoneOut
from app.schemas.rocks import Rock as RockOut
from app.services import audit
from app.services.events import publish_invalidate
from app.services.issues import issue_views, make_source_issue_once, source_issue_title
from app.services.teams import team_time_context


async def list_rocks(session: AsyncSession, team: Team, now: datetime) -> list[RockOut]:
    """The team's Rocks for the current quarter (company time), ordered by id."""
    ctx = await team_time_context(session, team, now)
    rocks = (
        await session.scalars(
            select(Rock)
            .where(Rock.team_id == team.id, Rock.quarter == ctx.current_quarter)
            .order_by(Rock.id)
        )
    ).all()
    if not rocks:
        return []

    milestones: dict[str, list[Milestone]] = defaultdict(list)
    for ms in await session.scalars(
        select(Milestone)
        .where(Milestone.rock_id.in_([r.id for r in rocks]))
        .order_by(Milestone.due_date, Milestone.id)
    ):
        milestones[ms.rock_id].append(ms)
    owner_ids = {r.owner_id for r in rocks}
    owners = {
        u.id: u for u in (await session.scalars(select(User).where(User.id.in_(owner_ids)))).all()
    }
    # The open Issue made from each Rock, in one query for the whole list.
    open_issues: dict[str, str] = {}
    for i in await session.scalars(
        select(Issue).where(
            Issue.team_id == team.id,
            Issue.solved_at.is_(None),
            Issue.source_rock_id.is_not(None),
            Issue.source_rock_id.in_([r.id for r in rocks]),
        )
    ):
        open_issues[i.source_rock_id] = i.id

    out: list[RockOut] = []
    for r in rocks:
        rows = milestones[r.id]
        facts = [MilestoneFacts(id=m.id, due_date=m.due_date, done=m.done) for m in rows]
        owner = owners[r.owner_id]
        out.append(
            RockOut(
                id=r.id,
                title=r.title,
                owner=UserRef(id=owner.id, name=owner.name),
                quarter=r.quarter,
                set_status=r.status,
                status=rock_status(r.status, facts, ctx.today),
                progress_percent=rock_progress(r.status, facts),
                milestones=[
                    MilestoneOut(
                        id=m.id,
                        title=m.title,
                        due_date=m.due_date,
                        done=m.done,
                        # Not done and due before today; a Milestone due today is not past due.
                        past_due=not m.done and m.due_date < ctx.today,
                    )
                    for m in rows
                ],
                open_issue_id=open_issues.get(r.id),
            )
        )
    return out


async def make_issue_from_rock(
    session: AsyncSession, team: Team, user: User, rock_id: str, now: datetime
) -> tuple[IssueOut, bool]:
    """Turn an off-track Rock into an Issue titled "<Rock>, off track". Returns (issue, created)."""
    ctx = await team_time_context(session, team, now)
    rock = (
        await session.scalars(select(Rock).where(Rock.id == rock_id, Rock.team_id == team.id))
    ).one_or_none()
    if rock is None:
        raise NotFound("Rock not found")
    if rock.quarter != ctx.current_quarter:
        raise ValidationFailed("Only a Rock of the current quarter can become an Issue")
    facts = [
        MilestoneFacts(id=m.id, due_date=m.due_date, done=m.done)
        for m in await session.scalars(select(Milestone).where(Milestone.rock_id == rock.id))
    ]
    if rock_status(rock.status, facts, ctx.today) != "off_track":
        raise ValidationFailed("Only an off-track Rock can become an Issue")

    issue, created = await make_source_issue_once(
        session,
        team,
        user,
        title=source_issue_title(rock.title, ", off track"),
        now=now,
        source_values={"source_rock_id": rock.id},
        index_elements=[Issue.source_rock_id],
        index_where="solved_at IS NULL AND source_rock_id IS NOT NULL",
        source_criteria=(Issue.source_rock_id == rock.id,),
    )
    if created:
        await audit.record(
            session,
            team_id=team.id,
            actor=user,
            at=now,
            action="issue.created",
            target_type="issue",
            target_id=issue.id,
            details={
                "title": issue.title,
                "priority": issue.priority,
                "source": {"kind": "rock", "rock_id": rock.id, "rock_title": rock.title},
            },
        )
        await publish_invalidate(session, team.id, "issues", "rocks")
    return (await issue_views(session, [issue]))[0], created
