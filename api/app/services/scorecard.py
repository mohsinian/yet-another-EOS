"""Scorecard: 13 weeks of every Measurable, score entry, and "Make it an Issue" (spec 2a).

Status is always computed by the domain (`measurable_status`), never here.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.report import SCORECARD_WEEKS
from app.domain.rules import measurable_status
from app.domain.timeutil import weeks_ending
from app.errors import Conflict, NotFound, PreconditionFailed, ValidationFailed
from app.models import Issue, Measurable, Score, Team, User
from app.schemas.common import UserRef
from app.schemas.issues import Issue as IssueOut
from app.schemas.scorecard import Goal, MeasurableRow, Scorecard, ScoreCell
from app.services import audit
from app.services.events import publish_invalidate
from app.services.issues import issue_views, make_source_issue_once, parse_if_match
from app.services.report_data import goal_of
from app.services.teams import team_time_context

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _float(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


def _cell(
    m: Measurable,
    week: date,
    value: Decimal | None,
    version: int,
    open_issue_id: str | None,
    current_week: date,
) -> ScoreCell:
    status = measurable_status(goal_of(m), value, week, current_week)
    return ScoreCell(
        week_start=week,
        value=_float(value),
        status=status,
        version=version,
        open_issue_id=open_issue_id,
    )


async def _measurable_in_team(session: AsyncSession, team: Team, measurable_id: str) -> Measurable:
    m = (
        await session.scalars(
            select(Measurable).where(Measurable.id == measurable_id, Measurable.team_id == team.id)
        )
    ).one_or_none()
    if m is None:
        raise NotFound("Measurable not found")
    return m


def _check_week(week: date, current_week: date, future_message: str) -> None:
    """Weeks are named by their Monday, and only the current week or a past one can be used."""
    if week.weekday() != 0:
        raise ValidationFailed("Weeks start on a Monday")
    if week > current_week:
        raise ValidationFailed(future_message)


async def load_cell(
    session: AsyncSession, team: Team, m: Measurable, week: date, current_week: date
) -> ScoreCell:
    """One cell as it is in the database right now (used after a write and for 412 details)."""
    row = (
        await session.execute(
            select(Score.value, Score.version).where(
                Score.measurable_id == m.id, Score.week_start == week
            )
        )
    ).one_or_none()
    open_issue_id = await session.scalar(
        select(Issue.id).where(
            Issue.team_id == team.id,
            Issue.source_measurable_id == m.id,
            Issue.source_week_start == week,
            Issue.solved_at.is_(None),
        )
    )
    value, version = (None, 0) if row is None else (row.value, row.version)
    return _cell(m, week, value, version, open_issue_id, current_week)


async def get_scorecard(session: AsyncSession, team: Team, now: datetime) -> Scorecard:
    """The 13 weeks ending at the current week, for every Measurable of the team.

    Three queries in total (Measurables, scores, open Issues), however many cells there are.
    """
    ctx = await team_time_context(session, team, now)
    weeks = weeks_ending(ctx.current_week, SCORECARD_WEEKS)
    rows = (
        await session.execute(
            select(Measurable, User)
            .join(User, User.id == Measurable.owner_id)
            .where(Measurable.team_id == team.id)
            .order_by(Measurable.sort_order, Measurable.id)
        )
    ).all()
    measurable_ids = [m.id for m, _ in rows]

    scores: dict[tuple[str, date], Score] = {}
    if measurable_ids:
        for s in await session.scalars(
            select(Score).where(
                Score.measurable_id.in_(measurable_ids), Score.week_start.in_(weeks)
            )
        ):
            scores[(s.measurable_id, s.week_start)] = s

    open_issues: dict[tuple[str, date], str] = {}
    for i in await session.scalars(
        select(Issue).where(
            Issue.team_id == team.id,
            Issue.solved_at.is_(None),
            Issue.source_measurable_id.is_not(None),
            Issue.source_week_start.in_(weeks),
        )
    ):
        open_issues[(i.source_measurable_id, i.source_week_start)] = i.id

    measurables: list[MeasurableRow] = []
    for m, owner in rows:
        cells = []
        for week in weeks:
            score = scores.get((m.id, week))
            cells.append(
                _cell(
                    m,
                    week,
                    score.value if score else None,
                    score.version if score else 0,
                    open_issues.get((m.id, week)),
                    ctx.current_week,
                )
            )
        measurables.append(
            MeasurableRow(
                id=m.id,
                name=m.name,
                unit=m.unit,
                owner=UserRef(id=owner.id, name=owner.name),
                goal=Goal(
                    type=m.goal_type,
                    value=_float(m.goal_value),
                    min=_float(m.goal_min),
                    max=_float(m.goal_max),
                ),
                cells=cells,
            )
        )
    return Scorecard(
        weeks=weeks,
        current_week=ctx.current_week,
        last_closed_week=ctx.last_closed_week,
        measurables=measurables,
    )


async def _stale(
    session: AsyncSession, team: Team, m: Measurable, week: date, current_week: date
) -> PreconditionFailed:
    current = await load_cell(session, team, m, week, current_week)
    return PreconditionFailed(
        "This score was changed by someone else",
        details={"current": current.model_dump(mode="json")},
    )


async def _save_last_write_wins(
    session: AsyncSession,
    m: Measurable,
    week: date,
    value: Decimal | None,
    user: User,
    now: datetime,
) -> Decimal | None:
    """No If-Match: the latest save wins; null deletes the row.

    Returns the value this write replaced (None when the cell was empty), read under the row
    lock, so when two people save the same cell at once each audit event names the value it
    really replaced, and only the request that really deleted a score reports one.
    """
    same_cell = (Score.measurable_id == m.id, Score.week_start == week)
    if value is None:
        return await session.scalar(delete(Score).where(*same_cell).returning(Score.value))
    for _ in range(2):
        previous = await session.scalar(select(Score.value).where(*same_cell).with_for_update())
        if previous is not None:
            await session.execute(
                update(Score)
                .where(*same_cell)
                .values(value=value, version=Score.version + 1, updated_at=now, updated_by=user.id)
            )
            return previous
        inserted = await session.scalar(
            pg_insert(Score)
            .values(
                measurable_id=m.id,
                week_start=week,
                value=value,
                version=1,
                updated_at=now,
                updated_by=user.id,
            )
            .on_conflict_do_nothing(index_elements=[Score.measurable_id, Score.week_start])
            .returning(Score.measurable_id)
        )
        if inserted is not None:
            return None
        # Someone created the cell in between (their insert has committed): lock it, update it.
    raise Conflict("This score was just changed by someone else; try again")


async def _save_if_unchanged(
    session: AsyncSession,
    team: Team,
    m: Measurable,
    week: date,
    value: Decimal | None,
    user: User,
    now: datetime,
    expected: int,
    current_week: date,
) -> Decimal | None:
    """With If-Match: write only if the row is still at the version the client saw.

    Returns the score the cell held before the write (None when it was empty), so the
    caller can tell a real change from a PUT that changed nothing.
    """
    same_cell = (Score.measurable_id == m.id, Score.week_start == week)
    if expected == 0:
        # The client saw no score. Insert only if still none; a row that exists is a conflict.
        if value is None:
            if await session.scalar(select(Score.version).where(*same_cell)) is not None:
                raise await _stale(session, team, m, week, current_week)
            return None
        inserted = await session.scalar(
            pg_insert(Score)
            .values(
                measurable_id=m.id,
                week_start=week,
                value=value,
                version=1,
                updated_at=now,
                updated_by=user.id,
            )
            .on_conflict_do_nothing(index_elements=[Score.measurable_id, Score.week_start])
            .returning(Score.version)
        )
        if inserted is None:
            raise await _stale(session, team, m, week, current_week)
        return None

    row = (
        await session.execute(
            select(Score.value, Score.version).where(*same_cell).with_for_update()
        )
    ).one_or_none()
    if row is None or row.version != expected:
        raise await _stale(session, team, m, week, current_week)
    if value is None:
        await session.execute(delete(Score).where(*same_cell))
    else:
        await session.execute(
            update(Score)
            .where(*same_cell)
            .values(
                value=value,
                version=Score.version + 1,
                updated_at=now,
                updated_by=user.id,
            )
        )
    return row.value


async def put_score(
    session: AsyncSession,
    team: Team,
    user: User,
    measurable_id: str,
    week_start: date,
    value: Decimal | None,
    if_match: str | None,
    now: datetime,
) -> ScoreCell:
    """Enter, change or clear one week's score. `if_match` is the optional lost-update check."""
    ctx = await team_time_context(session, team, now)
    m = await _measurable_in_team(session, team, measurable_id)
    _check_week(week_start, ctx.current_week, "Scores can't be entered for future weeks")
    expected = parse_if_match(if_match)
    if expected is None:
        previous = await _save_last_write_wins(session, m, week_start, value, user, now)
    else:
        previous = await _save_if_unchanged(
            session, team, m, week_start, value, user, now, expected, ctx.current_week
        )
    # The audit event describes only a change that really happened; a refused write (a stale
    # If-Match raised above) records nothing.
    details: dict[str, str | None] = {
        "measurable_id": m.id,
        "measurable_name": m.name,
        "week_start": audit.date_text(week_start),
    }
    if value is None:
        if previous is not None:
            await audit.record(
                session,
                team_id=team.id,
                actor=user,
                at=now,
                action="score.cleared",
                target_type="score",
                target_id=f"{m.id}:{audit.date_text(week_start)}",
                details={**details, "previous": audit.decimal_text(previous)},
            )
    elif previous is None or previous != value:
        await audit.record(
            session,
            team_id=team.id,
            actor=user,
            at=now,
            action="score.set",
            target_type="score",
            target_id=f"{m.id}:{audit.date_text(week_start)}",
            details={
                **details,
                "value": audit.decimal_text(value),
                "previous": audit.optional_decimal(previous),
            },
        )
    await publish_invalidate(session, team.id, "scorecard")
    return await load_cell(session, team, m, week_start, ctx.current_week)


def issue_title(measurable_name: str, week: date) -> str:
    """e.g. "New deals closed, week of Nov 2" (no strftime: it depends on the locale)."""
    return f"{measurable_name}, week of {MONTHS[week.month - 1]} {week.day}"


async def make_issue_from_score(
    session: AsyncSession,
    team: Team,
    user: User,
    measurable_id: str,
    week_start: date,
    now: datetime,
) -> tuple[IssueOut, bool]:
    """Turn an off-track Scorecard cell into an Issue (see make_source_issue_once)."""
    ctx = await team_time_context(session, team, now)
    m = await _measurable_in_team(session, team, measurable_id)
    _check_week(week_start, ctx.current_week, "Only the current or a past week can be an Issue")
    value = await session.scalar(
        select(Score.value).where(Score.measurable_id == m.id, Score.week_start == week_start)
    )
    if measurable_status(goal_of(m), value, week_start, ctx.current_week) != "off_track":
        raise ValidationFailed("Only an off-track score can become an Issue")

    issue, created = await make_source_issue_once(
        session,
        team,
        user,
        title=issue_title(m.name, week_start),
        now=now,
        source_values={"source_measurable_id": m.id, "source_week_start": week_start},
        index_elements=[Issue.source_measurable_id, Issue.source_week_start],
        index_where="solved_at IS NULL AND source_measurable_id IS NOT NULL",
        source_criteria=(Issue.source_measurable_id == m.id, Issue.source_week_start == week_start),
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
                "source": {
                    "kind": "scorecard",
                    "measurable_id": m.id,
                    "measurable_name": m.name,
                    "week_start": audit.date_text(week_start),
                },
            },
        )
        await publish_invalidate(session, team.id, "issues", "scorecard")
    return (await issue_views(session, [issue]))[0], created
