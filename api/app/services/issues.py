"""Issues: list, create, set priority, solve, and add a To-Do to an Issue (spec 2a).

Each change to an existing Issue locks its row (`SELECT ... FOR UPDATE`) before checking its
state, so two people editing the same Issue are applied one after the other. The "Make it an
Issue" insert (`make_source_issue_once`) is shared by all three sources (Scorecard cell, Rock,
To-Do); a partial unique index per source keeps it to one open Issue per source.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any, Literal

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.rules import IssueFacts, order_issues
from app.errors import Conflict, NotFound, PreconditionFailed, ValidationFailed
from app.models import Issue as IssueRow
from app.models import Measurable, Rock, Team, Todo, User
from app.schemas.common import UserRef
from app.schemas.issues import Issue as IssueOut
from app.schemas.issues import IssueCreate, RockIssueSource, ScorecardIssueSource, TodoIssueSource
from app.schemas.todos import Todo as TodoOut
from app.schemas.todos import TodoCreate
from app.services import audit
from app.services.events import publish_invalidate
from app.services.teams import owner_candidates, team_time_context

# If-Match is a version: 3, "3" or W/"3". Anything else is rejected.
_IF_MATCH = re.compile(r'(?:W/)?"([0-9]+)"|([0-9]+)')

# The database rejects longer Issue titles (the same limit as the create-Issue body).
MAX_TITLE_LENGTH = 200


def parse_if_match(raw: str | None) -> int | None:
    """The version the client last saw, from an If-Match header (None when it is absent)."""
    if raw is None:
        return None
    match = _IF_MATCH.fullmatch(raw.strip())
    if match is None:
        raise ValidationFailed("If-Match must be a version number, such as 3")
    return int(match.group(1) or match.group(2))


def source_issue_title(source_title: str, suffix: str) -> str:
    """An Issue title naming its source, e.g. "Hire VP of Sales, off track".

    The database caps titles at 200 characters: when the joined title would not fit, the
    source title is shortened and ended with "…" so the whole title is exactly 200.
    """
    title = f"{source_title}{suffix}"
    if len(title) <= MAX_TITLE_LENGTH:
        return title
    keep = MAX_TITLE_LENGTH - len("…") - len(suffix)
    return f"{source_title[:keep]}…{suffix}"


async def issue_views(session: AsyncSession, issues: Sequence[IssueRow]) -> list[IssueOut]:
    """Issues as the API shows them: owner names plus the title of each kind of source,
    with one query per kind of lookup, however many Issues there are."""
    if not issues:
        return []
    owner_ids = {i.owner_id for i in issues}
    owners = {
        u.id: u for u in (await session.scalars(select(User).where(User.id.in_(owner_ids)))).all()
    }
    measurable_ids = {i.source_measurable_id for i in issues if i.source_measurable_id}
    measurables: dict[str, Measurable] = {}
    if measurable_ids:
        rows = await session.scalars(select(Measurable).where(Measurable.id.in_(measurable_ids)))
        measurables = {m.id: m for m in rows.all()}
    rock_ids = {i.source_rock_id for i in issues if i.source_rock_id}
    rock_titles: dict[str, str] = {}
    if rock_ids:
        rows = await session.scalars(select(Rock).where(Rock.id.in_(rock_ids)))
        rock_titles = {r.id: r.title for r in rows.all()}
    todo_ids = {i.source_todo_id for i in issues if i.source_todo_id}
    todo_titles: dict[str, str] = {}
    if todo_ids:
        rows = await session.scalars(select(Todo).where(Todo.id.in_(todo_ids)))
        todo_titles = {t.id: t.title for t in rows.all()}

    out: list[IssueOut] = []
    for i in issues:
        owner = owners[i.owner_id]
        source = None
        if i.source_measurable_id is not None:
            m = measurables[i.source_measurable_id]
            source = ScorecardIssueSource(
                kind="scorecard",
                measurable_id=m.id,
                measurable_name=m.name,
                week_start=i.source_week_start,
            )
        elif i.source_rock_id is not None:
            source = RockIssueSource(
                kind="rock", rock_id=i.source_rock_id, rock_title=rock_titles[i.source_rock_id]
            )
        elif i.source_todo_id is not None:
            source = TodoIssueSource(
                kind="todo", todo_id=i.source_todo_id, todo_title=todo_titles[i.source_todo_id]
            )
        out.append(
            IssueOut(
                id=i.id,
                title=i.title,
                owner=UserRef(id=owner.id, name=owner.name),
                priority=i.priority,
                created_at=i.created_at,
                solved_at=i.solved_at,
                resolution_note=i.resolution_note,
                source=source,
                version=i.version,
            )
        )
    return out


async def issue_in_team(
    session: AsyncSession, team: Team, issue_id: str, *, lock: bool = False
) -> IssueRow:
    """The Issue, if it belongs to this team (open or solved). `lock` takes a row lock."""
    query = select(IssueRow).where(IssueRow.id == issue_id, IssueRow.team_id == team.id)
    if lock:
        query = query.with_for_update()
    issue = (await session.scalars(query)).one_or_none()
    if issue is None:
        raise NotFound("Issue not found")
    return issue


async def ensure_version(session: AsyncSession, issue: IssueRow, expected: int | None) -> None:
    """Refuse a change made against a version the Issue has moved past (412 with the current)."""
    if expected is None or expected == issue.version:
        return
    current = (await issue_views(session, [issue]))[0]
    raise PreconditionFailed(
        "This Issue was changed by someone else",
        details={"current": current.model_dump(mode="json")},
    )


async def list_issues(
    session: AsyncSession, team: Team, status: Literal["open", "solved"]
) -> list[IssueOut]:
    """Open Issues in meeting order (priority 5 first, oldest first); solved by newest solve."""
    if status == "solved":
        solved = await session.scalars(
            select(IssueRow)
            .where(IssueRow.team_id == team.id, IssueRow.solved_at.is_not(None))
            .order_by(IssueRow.solved_at.desc(), IssueRow.id)
        )
        return await issue_views(session, solved.all())
    open_rows = (
        await session.scalars(
            select(IssueRow).where(IssueRow.team_id == team.id, IssueRow.solved_at.is_(None))
        )
    ).all()
    by_id = {i.id: i for i in open_rows}
    facts = [
        IssueFacts(id=i.id, priority=i.priority, created_at=i.created_at, solved_at=None)
        for i in open_rows
    ]
    return await issue_views(session, [by_id[f.id] for f in order_issues(facts)])


async def create_issue(
    session: AsyncSession, team: Team, user: User, data: IssueCreate, now: datetime
) -> IssueOut:
    """A new Issue owned by the caller, with no source."""
    issue = IssueRow(
        team_id=team.id,
        title=data.title,
        owner_id=user.id,
        priority=data.priority,
        created_at=now,
        solved_at=None,
        resolution_note=None,
        source_measurable_id=None,
        source_week_start=None,
        source_rock_id=None,
        source_todo_id=None,
        version=1,
    )
    session.add(issue)
    await session.flush()
    await audit.record(
        session,
        team_id=team.id,
        actor=user,
        at=now,
        action="issue.created",
        target_type="issue",
        target_id=issue.id,
        details={"title": issue.title, "priority": issue.priority, "source": None},
    )
    await publish_invalidate(session, team.id, "issues")
    return (await issue_views(session, [issue]))[0]


async def insert_source_issue_once(
    session: AsyncSession,
    values: dict[str, Any],
    *,
    index_elements: Sequence[Any],
    index_where: str,
) -> str | None:
    """Insert the Issue unless an unsolved one already exists for this source.

    The insert uses ON CONFLICT DO NOTHING on the source's partial unique index
    (`index_elements` + `index_where` must match it exactly), so two "Make it an Issue"
    clicks at once cannot both create one: the loser gets no row back (None returned).
    `values` holds every column of the new Issue (team, title, owner, priority, created_at
    and the source columns).
    """
    stmt = (
        pg_insert(IssueRow)
        .values(**values)
        .on_conflict_do_nothing(index_elements=index_elements, index_where=text(index_where))
        .returning(IssueRow.id)
    )
    return await session.scalar(stmt)


async def open_source_issue(
    session: AsyncSession, team: Team, *source_criteria: Any
) -> IssueRow | None:
    """The one unsolved Issue made from this source (team-scoped), if any."""
    return (
        await session.scalars(
            select(IssueRow).where(
                IssueRow.team_id == team.id, IssueRow.solved_at.is_(None), *source_criteria
            )
        )
    ).one_or_none()


async def make_source_issue_once(
    session: AsyncSession,
    team: Team,
    user: User,
    *,
    title: str,
    now: datetime,
    source_values: dict[str, Any],
    index_elements: Sequence[Any],
    index_where: str,
    source_criteria: tuple[Any, ...],
) -> tuple[IssueRow, bool]:
    """Turn one kind of source (Scorecard cell, Rock, To-Do) into an Issue.

    Returns (issue, created). There is at most one unsolved Issue per source, and the partial
    unique index enforces it. The insert uses ON CONFLICT DO NOTHING on that index, so two
    clicks at once cannot both create one: the loser gets no row back. It then reads the
    winner's Issue (READ COMMITTED: a new statement sees rows committed by then) and returns
    it with created=False. If that Issue was solved in between, the insert is tried once
    more; a second conflict is a 409. Only a real insert publishes an event, so the caller
    publishes exactly once — when created is True.
    """
    values = {
        "team_id": team.id,
        "title": title,
        "owner_id": user.id,
        "priority": None,
        "created_at": now,
        **source_values,
    }
    new_id = await insert_source_issue_once(
        session, values, index_elements=index_elements, index_where=index_where
    )
    if new_id is None:
        existing = await open_source_issue(session, team, *source_criteria)
        if existing is not None:
            return existing, False
        new_id = await insert_source_issue_once(
            session, values, index_elements=index_elements, index_where=index_where
        )
        if new_id is None:
            raise Conflict("This Issue was just changed by someone else; try again")

    created = (await session.scalars(select(IssueRow).where(IssueRow.id == new_id))).one()
    return created, True


async def set_priority(
    session: AsyncSession,
    team: Team,
    user: User,
    issue_id: str,
    priority: int | None,
    expected: int | None,
    now: datetime,
) -> IssueOut:
    """Set or clear the priority of an open Issue."""
    issue = await issue_in_team(session, team, issue_id, lock=True)
    if issue.solved_at is not None:
        raise Conflict("Solved Issues can't be changed")
    await ensure_version(session, issue, expected)
    previous = issue.priority
    issue.priority = priority
    issue.version += 1
    await session.flush()
    if previous != priority:  # an unchanged priority records nothing
        await audit.record(
            session,
            team_id=team.id,
            actor=user,
            at=now,
            action="issue.priority_set",
            target_type="issue",
            target_id=issue.id,
            details={"title": issue.title, "from": previous, "to": priority},
        )
    await publish_invalidate(session, team.id, "issues")
    return (await issue_views(session, [issue]))[0]


async def solve_issue(
    session: AsyncSession, team: Team, user: User, issue_id: str, note: str, now: datetime
) -> IssueOut:
    """Close an Issue with a resolution note. A solved Issue frees its source (Scorecard
    cell, Rock or To-Do), so every list that shows a source can let it become one again."""
    issue = await issue_in_team(session, team, issue_id, lock=True)
    if issue.solved_at is not None:
        raise Conflict("This Issue is already solved")
    if now < issue.created_at:
        # Only when APP_NOW is set earlier than the data; the database would refuse it anyway.
        raise Conflict("This Issue was created after the app's current time (APP_NOW)")
    issue.solved_at = now
    issue.resolution_note = note
    issue.version += 1
    await session.flush()
    await audit.record(
        session,
        team_id=team.id,
        actor=user,
        at=now,
        action="issue.solved",
        target_type="issue",
        target_id=issue.id,
        details={"title": issue.title, "resolution_note": issue.resolution_note},
    )
    await publish_invalidate(session, team.id, "issues", "scorecard", "rocks", "todos")
    return (await issue_views(session, [issue]))[0]


async def add_issue_todo(
    session: AsyncSession, team: Team, user: User, issue_id: str, data: TodoCreate, now: datetime
) -> TodoOut:
    """A To-Do due in seven days (company time), linked to this Issue (open or solved)."""
    # Imported here, not at the top: todo_views lives in the To-Do services, which import
    # this module's "Make it an Issue" helpers (the one edge the cycle cannot carry).
    from app.services.todos import todo_views

    issue = await issue_in_team(session, team, issue_id)
    ctx = await team_time_context(session, team, now)
    candidates = await owner_candidates(session, team)
    owners = {u.id: u for u in candidates}
    if data.owner_id not in owners:
        raise ValidationFailed("That person can't own To-Dos in this team")
    todo = Todo(
        team_id=team.id,
        title=data.title,
        owner_id=data.owner_id,
        due_date=ctx.today + timedelta(days=7),
        done_at=None,
        source_issue_id=issue.id,
        created_at=now,
    )
    session.add(todo)
    await session.flush()
    await audit.record(
        session,
        team_id=team.id,
        actor=user,
        at=now,
        action="todo.created",
        target_type="todo",
        target_id=todo.id,
        details={
            "title": todo.title,
            "owner_id": todo.owner_id,
            "owner_name": owners[todo.owner_id].name,
            "due_date": audit.date_text(todo.due_date),
            "source_issue_id": todo.source_issue_id,
        },
    )
    await publish_invalidate(session, team.id, "todos", "issues")
    return (await todo_views(session, [todo], ctx.today))[0]
