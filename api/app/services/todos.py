"""To-Dos: the list, the weekly completion rate, done/undo, and Make it an Issue (spec 7a).

Services here flush and publish; the route commits. The rules (overdue, completion) come from
the domain module, never from this file.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.rules import TODO_COMPLETION_TARGET, TodoFacts, is_overdue, todo_completion
from app.errors import Conflict, NotFound, ValidationFailed
from app.models import Issue, Team, Todo, User
from app.schemas.common import UserRef
from app.schemas.issues import Issue as IssueOut
from app.schemas.todos import Completion, IssueRef, TodoCompletion
from app.schemas.todos import Todo as TodoOut
from app.services import audit
from app.services.events import publish_invalidate
from app.services.issues import issue_views, make_source_issue_once, source_issue_title
from app.services.teams import team_time_context


async def todo_views(session: AsyncSession, todos: Sequence[Todo], today: date) -> list[TodoOut]:
    """To-Dos as the API shows them: owner names, source Issue titles and the open Issue made
    from each To-Do, with one query per kind of lookup, however many To-Dos there are."""
    if not todos:
        return []
    owner_ids = {t.owner_id for t in todos}
    owners = {
        u.id: u for u in (await session.scalars(select(User).where(User.id.in_(owner_ids)))).all()
    }
    issue_ids = {t.source_issue_id for t in todos if t.source_issue_id}
    issue_titles: dict[str, str] = {}
    if issue_ids:
        rows = await session.execute(select(Issue.id, Issue.title).where(Issue.id.in_(issue_ids)))
        issue_titles = {row.id: row.title for row in rows}
    # The open Issue made from each To-Do, in one query for the whole list. The source FK
    # pairs the Issue with the To-Do's team, so no team filter is needed here.
    open_issues: dict[str, str] = {}
    todo_ids = [t.id for t in todos]
    for i in await session.scalars(
        select(Issue).where(Issue.solved_at.is_(None), Issue.source_todo_id.in_(todo_ids))
    ):
        open_issues[i.source_todo_id] = i.id

    out: list[TodoOut] = []
    for t in todos:
        owner = owners[t.owner_id]
        source = None
        if t.source_issue_id is not None:
            source = IssueRef(id=t.source_issue_id, title=issue_titles[t.source_issue_id])
        out.append(
            TodoOut(
                id=t.id,
                title=t.title,
                owner=UserRef(id=owner.id, name=owner.name),
                due_date=t.due_date,
                done_at=t.done_at,
                created_at=t.created_at,
                overdue=is_overdue(_facts(t), today),
                source_issue=source,
                open_issue_id=open_issues.get(t.id),
            )
        )
    return out


def _facts(t: Todo) -> TodoFacts:
    return TodoFacts(id=t.id, due_date=t.due_date, done_at=t.done_at, created_at=t.created_at)


async def todo_in_team(
    session: AsyncSession, team: Team, todo_id: str, *, lock: bool = False
) -> Todo:
    """The To-Do, if it belongs to this team. `lock` takes a row lock and re-reads the row."""
    query = select(Todo).where(Todo.id == todo_id, Todo.team_id == team.id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    todo = (await session.scalars(query)).one_or_none()
    if todo is None:
        raise NotFound("To-Do not found")
    return todo


async def list_todos(
    session: AsyncSession,
    team: Team,
    status: Literal["open", "done", "all"],
    created_since: datetime | None,
    now: datetime,
) -> list[TodoOut]:
    """Open To-Dos by due date, done ones by when they were finished (newest first).

    `created_since` keeps only To-Dos created at or after that instant (the meeting's Conclude
    section uses it to show the To-Dos made in this meeting).
    """
    ctx = await team_time_context(session, team, now)
    open_rows: list[Todo] = []
    done_rows: list[Todo] = []
    if status in ("open", "all"):
        query = (
            select(Todo)
            .where(Todo.team_id == team.id, Todo.done_at.is_(None))
            .order_by(Todo.due_date, Todo.id)
        )
        if created_since is not None:
            query = query.where(Todo.created_at >= created_since)
        open_rows = list((await session.scalars(query)).all())
    if status in ("done", "all"):
        query = (
            select(Todo)
            .where(Todo.team_id == team.id, Todo.done_at.is_not(None))
            .order_by(Todo.done_at.desc(), Todo.id)
        )
        if created_since is not None:
            query = query.where(Todo.created_at >= created_since)
        done_rows = list((await session.scalars(query)).all())
    return await todo_views(session, open_rows + done_rows, ctx.today)


async def todo_completion_for_week(
    session: AsyncSession, team: Team, week_start: date | None, now: datetime
) -> TodoCompletion:
    """Share of the To-Dos due in a week that were done before the next Monday.

    Defaults to the last closed week. `completion` is null when nothing was due that week.
    """
    ctx = await team_time_context(session, team, now)
    week = week_start or ctx.last_closed_week
    if week.weekday() != 0:
        raise ValidationFailed("week_start must be a Monday")
    todos = (await session.scalars(select(Todo).where(Todo.team_id == team.id))).all()
    result = todo_completion([_facts(t) for t in todos], week, ctx.timezone)
    completion = None
    if result is not None:
        completion = Completion(
            due=result.due,
            done=result.done,
            rate_percent=result.rate_percent,
            meets_target=result.meets_target,
        )
    return TodoCompletion(
        week_start=week,
        target_percent=int(TODO_COMPLETION_TARGET * 100),
        completion=completion,
    )


async def set_todo_done(
    session: AsyncSession, team: Team, user: User, todo_id: str, done: bool, now: datetime
) -> TodoOut:
    """Mark done (keeping the original done time if it was already done) or undo."""
    ctx = await team_time_context(session, team, now)
    # Locked: two clicks at once are applied one after the other, so the second sees the first's
    # result (keeps the first done time, and records no second audit event).
    todo = await todo_in_team(session, team, todo_id, lock=True)
    was_done = todo.done_at is not None
    if done:
        if todo.done_at is None:
            if now < todo.created_at:
                # Only when APP_NOW is set earlier than the data; the database would refuse it.
                raise Conflict("This To-Do was created after the app's current time (APP_NOW)")
            todo.done_at = now
    else:
        todo.done_at = None
    await session.flush()
    if done != was_done:  # an unchanged To-Do records nothing
        await audit.record(
            session,
            team_id=team.id,
            actor=user,
            at=now,
            action="todo.done" if done else "todo.reopened",
            target_type="todo",
            target_id=todo.id,
            details={"title": todo.title},
        )
    await publish_invalidate(session, team.id, "todos")
    return (await todo_views(session, [todo], ctx.today))[0]


async def make_issue_from_todo(
    session: AsyncSession, team: Team, user: User, todo_id: str, now: datetime
) -> tuple[IssueOut, bool]:
    """Turn an overdue To-Do into an Issue titled "<To-Do>, overdue". Returns (issue, created)."""
    ctx = await team_time_context(session, team, now)
    todo = await todo_in_team(session, team, todo_id)
    if not is_overdue(_facts(todo), ctx.today):
        raise ValidationFailed("Only an overdue To-Do can become an Issue")

    issue, created = await make_source_issue_once(
        session,
        team,
        user,
        title=source_issue_title(todo.title, ", overdue"),
        now=now,
        source_values={"source_todo_id": todo.id},
        index_elements=[Issue.source_todo_id],
        index_where="solved_at IS NULL AND source_todo_id IS NOT NULL",
        source_criteria=(Issue.source_todo_id == todo.id,),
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
                "source": {"kind": "todo", "todo_id": todo.id, "todo_title": todo.title},
            },
        )
        await publish_invalidate(session, team.id, "issues", "todos")
    return (await issue_views(session, [issue]))[0], created
