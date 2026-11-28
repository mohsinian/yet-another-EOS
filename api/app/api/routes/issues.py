"""Issue routes: list, create, set priority, solve, and add a To-Do to an Issue (spec 2a)."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Header

from app.deps import ClockDep, SessionDep, TeamRead, TeamWrite
from app.schemas.issues import Issue, IssueCreate, IssueSolve, IssueUpdate
from app.schemas.meta import ErrorResponse
from app.schemas.todos import Todo, TodoCreate
from app.services import issues as issues_service
from app.services.issues import parse_if_match

router = APIRouter(tags=["issues"])

ERRORS = {
    401: {"model": ErrorResponse},
    403: {"model": ErrorResponse},
    404: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
}
IF_MATCH = Annotated[
    str | None,
    Header(alias="If-Match", description='The Issue version you last saw: 3, "3" or W/"3"'),
]
PRECONDITION = {412: {"model": ErrorResponse, "description": "If-Match is stale"}}


@router.get(
    "/teams/{team_id}/issues",
    operation_id="listIssues",
    summary="Issues: open in meeting order, or solved newest first",
    responses={401: ERRORS[401], 403: ERRORS[403], 404: ERRORS[404], 422: ERRORS[422]},
)
async def list_issues(
    access: TeamRead,
    session: SessionDep,
    status: Literal["open", "solved"] = "open",
) -> list[Issue]:
    return await issues_service.list_issues(session, access.team, status)


@router.post(
    "/teams/{team_id}/issues",
    operation_id="createIssue",
    summary="Create an Issue owned by the caller",
    status_code=201,
    responses=ERRORS,
)
async def create_issue(
    body: IssueCreate,
    access: TeamWrite,
    session: SessionDep,
    clock: ClockDep,
) -> Issue:
    issue = await issues_service.create_issue(session, access.team, access.user, body, clock.now())
    await session.commit()
    return issue


@router.patch(
    "/teams/{team_id}/issues/{issue_id}",
    operation_id="updateIssue",
    summary="Set or clear an open Issue's priority",
    responses={**ERRORS, 409: {"model": ErrorResponse}, **PRECONDITION},
)
async def update_issue(
    issue_id: str,
    body: IssueUpdate,
    access: TeamWrite,
    session: SessionDep,
    clock: ClockDep,
    if_match: IF_MATCH = None,
) -> Issue:
    issue = await issues_service.set_priority(
        session,
        access.team,
        access.user,
        issue_id,
        body.priority,
        parse_if_match(if_match),
        clock.now(),
    )
    await session.commit()
    return issue


@router.post(
    "/teams/{team_id}/issues/{issue_id}/solve",
    operation_id="solveIssue",
    summary="Solve an Issue with a resolution note",
    responses={**ERRORS, 409: {"model": ErrorResponse}},
)
async def solve_issue(
    issue_id: str,
    body: IssueSolve,
    access: TeamWrite,
    session: SessionDep,
    clock: ClockDep,
) -> Issue:
    issue = await issues_service.solve_issue(
        session, access.team, access.user, issue_id, body.resolution_note, clock.now()
    )
    await session.commit()
    return issue


@router.post(
    "/teams/{team_id}/issues/{issue_id}/todos",
    operation_id="addIssueTodo",
    summary="Add a To-Do to an Issue, due in seven days",
    status_code=201,
    responses=ERRORS,
)
async def add_issue_todo(
    issue_id: str,
    body: TodoCreate,
    access: TeamWrite,
    session: SessionDep,
    clock: ClockDep,
) -> Todo:
    todo = await issues_service.add_issue_todo(
        session, access.team, access.user, issue_id, body, clock.now()
    )
    await session.commit()
    return todo
