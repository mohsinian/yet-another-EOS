"""Rock routes: the current quarter's Rocks and their Milestones, and Make it an Issue (spec 7a)."""

from __future__ import annotations

from fastapi import APIRouter, Response

from app.deps import ClockDep, SessionDep, TeamRead, TeamWrite
from app.schemas.issues import Issue
from app.schemas.meta import ErrorResponse
from app.schemas.rocks import Rock
from app.services import rocks as rocks_service

router = APIRouter(tags=["rocks"])

ERRORS = {
    401: {"model": ErrorResponse},
    403: {"model": ErrorResponse},
    404: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
}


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


@router.post(
    "/teams/{team_id}/rocks/{rock_id}/issue",
    operation_id="makeIssueFromRock",
    summary="Make an Issue from an off-track Rock (one open Issue per Rock)",
    status_code=200,
    responses={
        200: {"model": Issue, "description": "The Issue already existed"},
        201: {"model": Issue, "description": "A new Issue was created"},
        **ERRORS,
        409: {"model": ErrorResponse},
    },
)
async def make_issue_from_rock(
    rock_id: str,
    access: TeamWrite,
    session: SessionDep,
    clock: ClockDep,
    response: Response,
) -> Issue:
    issue, created = await rocks_service.make_issue_from_rock(
        session, access.team, access.user, rock_id, clock.now()
    )
    await session.commit()
    if created:
        response.status_code = 201
    return issue
