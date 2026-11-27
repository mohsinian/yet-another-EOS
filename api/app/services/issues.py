"""Issues: list, create, set priority, solve, and add a To-Do to an Issue (spec 2a).

Each change to an existing Issue locks its row (`SELECT ... FOR UPDATE`) before checking its
state, so two people editing the same Issue are applied one after the other.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.rules import IssueFacts, order_issues
from app.errors import Conflict, NotFound, PreconditionFailed, ValidationFailed
from app.models import Issue as IssueRow
from app.models import Measurable, Team, Todo, User
from app.schemas.common import UserRef
from app.schemas.issues import Issue as IssueOut
from app.schemas.issues import IssueCreate, IssueSource
from app.schemas.todos import Todo as TodoOut
from app.schemas.todos import TodoCreate
from app.services.events import publish_invalidate
from app.services.teams import owner_candidates, team_time_context
from app.services.todos import todo_views

# If-Match is a version: 3, "3" or W/"3". Anything else is rejected.
_IF_MATCH = re.compile(r'(?:W/)?"([0-9]+)"|([0-9]+)')


def parse_if_match(raw: str | None) -> int | None:
    """The version the client last saw, from an If-Match header (None when it is absent)."""
    if raw is None:
        return None
    match = _IF_MATCH.fullmatch(raw.strip())
    if match is None:
        raise ValidationFailed("If-Match must be a version number, such as 3")
    return int(match.group(1) or match.group(2))


async def issue_views(session: AsyncSession, issues: Sequence[IssueRow]) -> list[IssueOut]:
    """Issues as the API shows them: owner names and source Measurable names, in two queries."""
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

    out: list[IssueOut] = []
    for i in issues:
        owner = owners[i.owner_id]
        source = None
        if i.source_measurable_id is not None:
            m = measurables[i.source_measurable_id]
            source = IssueSource(
                measurable_id=m.id, measurable_name=m.name, week_start=i.source_week_start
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
    """A new Issue owned by the caller, with no Scorecard source."""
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
        version=1,
    )
    session.add(issue)
    await session.flush()
    await publish_invalidate(session, team.id, "issues")
    return (await issue_views(session, [issue]))[0]


async def set_priority(
    session: AsyncSession,
    team: Team,
    issue_id: str,
    priority: int | None,
    expected: int | None,
) -> IssueOut:
    """Set or clear the priority of an open Issue."""
    issue = await issue_in_team(session, team, issue_id, lock=True)
    if issue.solved_at is not None:
        raise Conflict("Solved Issues can't be changed")
    await ensure_version(session, issue, expected)
    issue.priority = priority
    issue.version += 1
    await session.flush()
    await publish_invalidate(session, team.id, "issues")
    return (await issue_views(session, [issue]))[0]


async def solve_issue(
    session: AsyncSession, team: Team, issue_id: str, note: str, now: datetime
) -> IssueOut:
    """Close an Issue with a resolution note. A solved Issue frees its Scorecard cell."""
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
    await publish_invalidate(session, team.id, "issues", "scorecard")
    return (await issue_views(session, [issue]))[0]


async def add_issue_todo(
    session: AsyncSession, team: Team, issue_id: str, data: TodoCreate, now: datetime
) -> TodoOut:
    """A To-Do due in seven days (company time), linked to this Issue (open or solved)."""
    issue = await issue_in_team(session, team, issue_id)
    ctx = await team_time_context(session, team, now)
    candidate_ids = {u.id for u in await owner_candidates(session, team)}
    if data.owner_id not in candidate_ids:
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
    await publish_invalidate(session, team.id, "todos", "issues")
    return (await todo_views(session, [todo], ctx.today))[0]
