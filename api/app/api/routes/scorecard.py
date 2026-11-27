"""Scorecard routes: the 13-week grid, score entry, and Make it an Issue (spec 2a)."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Header, Response

from app.deps import ClockDep, SessionDep, TeamRead, TeamWrite
from app.schemas.issues import Issue
from app.schemas.meta import ErrorResponse
from app.schemas.scorecard import Scorecard, ScoreCell, ScoreUpdate
from app.services import scorecard as scorecard_service

router = APIRouter(tags=["scorecard"])

ERRORS = {
    401: {"model": ErrorResponse},
    403: {"model": ErrorResponse},
    404: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
}
IF_MATCH = Annotated[
    str | None,
    Header(alias="If-Match", description='The score version you last saw: 3, "3" or W/"3"'),
]


@router.get(
    "/teams/{team_id}/scorecard",
    operation_id="getScorecard",
    summary="The Scorecard: every Measurable for the last 13 weeks",
    responses={401: ERRORS[401], 403: ERRORS[403], 404: ERRORS[404]},
)
async def get_scorecard(access: TeamRead, session: SessionDep, clock: ClockDep) -> Scorecard:
    return await scorecard_service.get_scorecard(session, access.team, clock.now())


@router.put(
    "/teams/{team_id}/measurables/{measurable_id}/scores/{week_start}",
    operation_id="putScore",
    summary="Enter, change or clear one week's score (last save wins unless If-Match is sent)",
    responses={
        **ERRORS,
        412: {
            "model": ErrorResponse,
            "description": "If-Match is stale; details.current holds the cell as it is now",
        },
    },
)
async def put_score(
    measurable_id: str,
    week_start: date,
    body: ScoreUpdate,
    access: TeamWrite,
    session: SessionDep,
    clock: ClockDep,
    if_match: IF_MATCH = None,
) -> ScoreCell:
    cell = await scorecard_service.put_score(
        session,
        access.team,
        access.user,
        measurable_id,
        week_start,
        body.value,
        if_match,
        clock.now(),
    )
    await session.commit()
    return cell


@router.post(
    "/teams/{team_id}/measurables/{measurable_id}/scores/{week_start}/issue",
    operation_id="makeIssueFromScore",
    summary="Make an Issue from an off-track score (one per Measurable and week)",
    status_code=200,
    responses={
        200: {"model": Issue, "description": "The Issue already existed"},
        201: {"model": Issue, "description": "A new Issue was created"},
        **ERRORS,
        409: {"model": ErrorResponse},
    },
)
async def make_issue_from_score(
    measurable_id: str,
    week_start: date,
    access: TeamWrite,
    session: SessionDep,
    clock: ClockDep,
    response: Response,
) -> Issue:
    issue, created = await scorecard_service.make_issue_from_score(
        session, access.team, access.user, measurable_id, week_start, clock.now()
    )
    await session.commit()
    if created:
        response.status_code = 201
    return issue
