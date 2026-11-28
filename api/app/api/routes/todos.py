"""To-Do routes: the list, the weekly completion rate, done/undo, and Make it an Issue (spec 7a)."""

from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, Response
from pydantic import AwareDatetime

from app.deps import ClockDep, SessionDep, TeamRead, TeamWrite
from app.schemas.issues import Issue
from app.schemas.meta import ErrorResponse
from app.schemas.todos import Todo, TodoCompletion, TodoUpdate
from app.services import todos as todos_service

router = APIRouter(tags=["todos"])

ERRORS = {
    401: {"model": ErrorResponse},
    403: {"model": ErrorResponse},
    404: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
}


@router.get(
    "/teams/{team_id}/todos",
    operation_id="listTodos",
    summary="To-Dos: open by due date, or done newest first; optionally only recently created",
    responses=ERRORS,
)
async def list_todos(
    access: TeamRead,
    session: SessionDep,
    clock: ClockDep,
    status: Literal["open", "done", "all"] = "open",
    created_since: AwareDatetime | None = None,
) -> list[Todo]:
    return await todos_service.list_todos(session, access.team, status, created_since, clock.now())


# Declared before any /todos/{todo_id} route so "completion" is never read as an id.
@router.get(
    "/teams/{team_id}/todos/completion",
    operation_id="getTodoCompletion",
    summary="Share of the To-Dos due in a week that were done on time (target 90%)",
    responses=ERRORS,
)
async def get_todo_completion(
    access: TeamRead,
    session: SessionDep,
    clock: ClockDep,
    week_start: date | None = None,
) -> TodoCompletion:
    return await todos_service.todo_completion_for_week(
        session, access.team, week_start, clock.now()
    )


@router.patch(
    "/teams/{team_id}/todos/{todo_id}",
    operation_id="updateTodo",
    summary="Mark a To-Do done or undo it",
    responses=ERRORS,
)
async def update_todo(
    todo_id: str,
    body: TodoUpdate,
    access: TeamWrite,
    session: SessionDep,
    clock: ClockDep,
) -> Todo:
    todo = await todos_service.set_todo_done(
        session, access.team, access.user, todo_id, body.done, clock.now()
    )
    await session.commit()
    return todo


@router.post(
    "/teams/{team_id}/todos/{todo_id}/issue",
    operation_id="makeIssueFromTodo",
    summary="Make an Issue from an overdue To-Do (one open Issue per To-Do)",
    status_code=200,
    responses={
        200: {"model": Issue, "description": "The Issue already existed"},
        201: {"model": Issue, "description": "A new Issue was created"},
        **ERRORS,
        409: {"model": ErrorResponse},
    },
)
async def make_issue_from_todo(
    todo_id: str,
    access: TeamWrite,
    session: SessionDep,
    clock: ClockDep,
    response: Response,
) -> Issue:
    issue, created = await todos_service.make_issue_from_todo(
        session, access.team, access.user, todo_id, clock.now()
    )
    await session.commit()
    if created:
        response.status_code = 201
    return issue
