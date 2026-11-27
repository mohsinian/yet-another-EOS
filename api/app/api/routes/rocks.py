"""Rock routes: the current quarter's Rocks and their Milestones (spec 2a). Read-only."""

from __future__ import annotations

from fastapi import APIRouter

from app.deps import ClockDep, SessionDep, TeamRead
from app.schemas.meta import ErrorResponse
from app.schemas.rocks import Rock
from app.services import rocks as rocks_service

router = APIRouter(tags=["rocks"])


@router.get(
    "/teams/{team_id}/rocks",
    operation_id="listRocks",
    summary="Rocks for the current quarter, with progress and Milestones",
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
)
async def list_rocks(access: TeamRead, session: SessionDep, clock: ClockDep) -> list[Rock]:
    return await rocks_service.list_rocks(session, access.team, clock.now())
