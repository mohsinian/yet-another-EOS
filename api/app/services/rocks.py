"""Rocks for the current quarter, with their Milestones (spec 2a). Read-only."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.rules import MilestoneFacts, rock_progress, rock_status
from app.models import Milestone, Rock, Team, User
from app.schemas.common import UserRef
from app.schemas.rocks import Milestone as MilestoneOut
from app.schemas.rocks import Rock as RockOut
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
            )
        )
    return out
