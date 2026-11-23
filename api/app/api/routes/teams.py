from __future__ import annotations

from fastapi import APIRouter

from app.deps import ClockDep, SessionDep, TeamRead
from app.models import User
from app.schemas.auth import CompanyRef, Role
from app.schemas.meta import ErrorResponse
from app.schemas.teams import Member, TeamDetail, TimeContextOut, Viewer
from app.services.teams import company_of, owner_candidates, team_members, team_time_context

router = APIRouter(tags=["teams"])

TEAM_ERRORS = {
    401: {"model": ErrorResponse},
    403: {"model": ErrorResponse},
    404: {"model": ErrorResponse},
}


@router.get(
    "/teams/{team_id}",
    operation_id="getTeam",
    summary="Team, members, who can own items, and the company-time calendar",
    responses=TEAM_ERRORS,
)
async def get_team(access: TeamRead, session: SessionDep, clock: ClockDep) -> TeamDetail:
    team, user = access.team, access.user
    company = await company_of(session, team.company_id)
    ctx = await team_time_context(session, team, clock.now())
    return TeamDetail(
        id=team.id,
        name=team.name,
        company=CompanyRef(id=company.id, name=company.name, timezone=company.timezone),
        members=[_member(u) for u in await team_members(session, team.id)],
        owner_candidates=[_member(u) for u in await owner_candidates(session, team)],
        viewer=Viewer(id=user.id, role=Role(user.role), can_write=access.can_write),
        context=TimeContextOut(
            now=ctx.now,
            timezone=company.timezone,
            today=ctx.today,
            current_week=ctx.current_week,
            last_closed_week=ctx.last_closed_week,
            current_quarter=ctx.current_quarter,
        ),
    )


def _member(user: User) -> Member:
    return Member(id=user.id, name=user.name, role=Role(user.role))
