"""Team and membership queries shared by the auth and team routes."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.timeutil import TimeContext, time_context
from app.models import Company, Membership, Team, User

ROLE_ORDER = {"admin": 0, "team_member": 1, "observer": 2}


async def company_of(session: AsyncSession, company_id: str) -> Company:
    company = await session.get(Company, company_id)
    assert company is not None, "users and teams always belong to a company (FK)"
    return company


async def team_time_context(session: AsyncSession, team: Team, now: datetime) -> TimeContext:
    company = await company_of(session, team.company_id)
    return time_context(now, ZoneInfo(company.timezone))


async def accessible_teams(session: AsyncSession, user: User) -> list[Team]:
    """Admins can open every team in their company; everyone else only their own teams."""
    query = select(Team).where(Team.company_id == user.company_id).order_by(Team.name)
    if user.role != "admin":
        query = query.join(Membership, Membership.team_id == Team.id).where(
            Membership.user_id == user.id
        )
    return list((await session.scalars(query)).all())


async def teams_by_user(session: AsyncSession) -> dict[str, list[Team]]:
    """Seeded memberships for every user (for the sign-in screen), teams ordered by name."""
    rows = await session.execute(
        select(Membership.user_id, Team)
        .join(Team, Team.id == Membership.team_id)
        .order_by(Team.name)
    )
    result: dict[str, list[Team]] = defaultdict(list)
    for user_id, team in rows.all():
        result[user_id].append(team)
    return result


async def team_members(session: AsyncSession, team_id: str) -> list[User]:
    rows = await session.scalars(
        select(User)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.team_id == team_id)
        .order_by(User.name)
    )
    return list(rows.all())


async def owner_candidates(session: AsyncSession, team: Team) -> list[User]:
    """Who may own items in this team: its admins and team members, plus every company admin."""
    members = await team_members(session, team.id)
    admins = await session.scalars(
        select(User).where(User.company_id == team.company_id, User.role == "admin")
    )
    by_id = {u.id: u for u in members if u.role != "observer"}
    by_id.update({u.id: u for u in admins.all()})
    return sorted(by_id.values(), key=lambda u: u.name)
