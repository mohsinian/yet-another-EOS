"""The database itself rejects rows that break the rules (raw SQL, no API in the way)."""

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.seed import truncate_all

NOW = datetime(2026, 11, 11, 15, 0, tzinfo=UTC)
MONDAY = date(2026, 11, 9)

ISSUE_SQL = """
    INSERT INTO issues (id, team_id, title, owner_id, priority, created_at,
                        source_measurable_id, source_week_start, source_rock_id, source_todo_id)
    VALUES (:id, :team_id, :title, :owner_id, :priority, :created_at,
            :source_measurable_id, :source_week_start, :source_rock_id, :source_todo_id)
"""
TODO_SQL = """
    INSERT INTO todos (id, team_id, title, owner_id, due_date, created_at, source_issue_id)
    VALUES (:id, :team_id, :title, :owner_id, :due_date, :created_at, :source_issue_id)
"""
MEETING_SQL = """
    INSERT INTO meetings (id, team_id, facilitator_id, started_at,
                          current_section, section_started_at)
    VALUES (:id, :team_id, :facilitator_id, :started_at, 'scorecard', :started_at)
"""
ATTENDEE_SQL = (
    "INSERT INTO meeting_attendees (meeting_id, user_id, joined_at) "
    "VALUES (:meeting_id, :user_id, :joined_at)"
)
RATING_SQL = (
    "INSERT INTO meeting_ratings (meeting_id, user_id, rating, rated_at) "
    "VALUES (:meeting_id, :user_id, :rating, :rated_at)"
)
SCORE_SQL = "INSERT INTO scores (measurable_id, week_start, value) VALUES (:m, :week, :value)"
MEASURABLE_SQL = """
    INSERT INTO measurables (id, team_id, name, owner_id, unit, goal_type, goal_min, goal_max)
    VALUES (:id, 'team_lead', 'Turnaround', 'u2', 'days', 'between', :goal_min, :goal_max)
"""


def issue(**overrides: Any) -> dict[str, Any]:
    """Parameters of a valid team_lead issue owned by u2, with any field overridden."""
    params: dict[str, Any] = {
        "id": "i90",
        "team_id": "team_lead",
        "title": "Test issue",
        "owner_id": "u2",
        "priority": 3,
        "created_at": NOW,
        "source_measurable_id": None,
        "source_week_start": None,
        "source_rock_id": None,
        "source_todo_id": None,
    }
    params.update(overrides)
    return params


def todo(**overrides: Any) -> dict[str, Any]:
    params: dict[str, Any] = {
        "id": "t90",
        "team_id": "team_lead",
        "title": "Test to-do",
        "owner_id": "u2",
        "due_date": date(2026, 11, 18),
        "created_at": NOW,
        "source_issue_id": None,
    }
    params.update(overrides)
    return params


def meeting(**overrides: Any) -> dict[str, Any]:
    params: dict[str, Any] = {
        "id": "mt90",
        "team_id": "team_lead",
        "facilitator_id": "u2",
        "started_at": NOW,
    }
    params.update(overrides)
    return params


async def rejected(session: AsyncSession, sql: str, **params: Any) -> IntegrityError:
    """The statement fails with a constraint violation; only that statement is rolled back.

    Returns the error so a test can check which rule fired (`str(error.orig)`).
    """
    with pytest.raises(IntegrityError) as error:
        async with session.begin_nested():  # SAVEPOINT, so the session stays usable
            await session.execute(text(sql), params)
    return error.value


async def accepted(session: AsyncSession, sql: str, **params: Any) -> None:
    await session.execute(text(sql), params)


async def test_issue_priority_is_1_to_5_or_empty(session: AsyncSession) -> None:
    await rejected(session, ISSUE_SQL, **issue(priority=6))
    await rejected(session, ISSUE_SQL, **issue(priority=0))
    await accepted(session, ISSUE_SQL, **issue(id="i90", priority=5))
    await accepted(session, ISSUE_SQL, **issue(id="i91", priority=1))
    await accepted(session, ISSUE_SQL, **issue(id="i92", priority=None))


async def test_meeting_rating_is_1_to_10(session: AsyncSession) -> None:
    # u4 attended mt1 and has not rated it yet, so nothing but the rating can reject these.
    await rejected(session, RATING_SQL, meeting_id="mt1", user_id="u4", rating=11, rated_at=NOW)
    await rejected(session, RATING_SQL, meeting_id="mt1", user_id="u4", rating=0, rated_at=NOW)
    await accepted(session, RATING_SQL, meeting_id="mt1", user_id="u4", rating=10, rated_at=NOW)


async def test_score_value_is_finite_and_week_starts_on_a_monday(session: AsyncSession) -> None:
    # m1 has no score for the week of 2026-11-09 yet.
    await rejected(session, SCORE_SQL, m="m1", week=MONDAY, value=Decimal("NaN"))
    await rejected(session, SCORE_SQL, m="m1", week=MONDAY, value=Decimal("Infinity"))
    await rejected(session, SCORE_SQL, m="m1", week=date(2026, 11, 10), value=5)  # a Tuesday
    await accepted(session, SCORE_SQL, m="m1", week=MONDAY, value=5)


async def test_one_open_issue_per_measurable_and_week(session: AsyncSession) -> None:
    # i5 is open and was made from m1 for the week of 2026-11-02.
    await rejected(
        session, ISSUE_SQL, **issue(source_measurable_id="m1", source_week_start=date(2026, 11, 2))
    )
    # i6 was made from m4 for the week of 2026-10-26 but is solved, so a new one is fine.
    await accepted(
        session, ISSUE_SQL, **issue(source_measurable_id="m4", source_week_start=date(2026, 10, 26))
    )


async def test_one_active_meeting_per_team(session: AsyncSession) -> None:
    # The seeded meetings mt1 and mt2 have both ended, so team_lead may start one...
    await accepted(session, MEETING_SQL, **meeting())
    # ...but not a second one while the first is still running.
    await rejected(session, MEETING_SQL, **meeting(id="mt91"))
    # Other teams are not affected.
    await accepted(
        session, MEETING_SQL, **meeting(id="mt92", team_id="team_sales", facilitator_id="u6")
    )
    await accepted(
        session, MEETING_SQL, **meeting(id="mt93", team_id="team_ops", facilitator_id="u8")
    )


async def test_issue_owner_is_a_team_member(session: AsyncSession) -> None:
    # u5 is an observer: observers never own anything.
    error = await rejected(session, ISSUE_SQL, **issue(owner_id="u5"))
    assert "owner u5 is an observer" in str(error.orig)
    # u6 is a team member, but of team_sales.
    error = await rejected(session, ISSUE_SQL, **issue(owner_id="u6"))
    assert "owner u6 is not a member of team team_lead" in str(error.orig)
    # u1 is an admin: admins count as members of every team, also of team_sales, where u1
    # has no membership row.
    await accepted(session, ISSUE_SQL, **issue(team_id="team_sales", owner_id="u1"))


async def test_todo_source_issue_belongs_to_the_same_team(session: AsyncSession) -> None:
    # i1 is a team_lead issue; this to-do belongs to team_sales.
    await rejected(
        session, TODO_SQL, **todo(team_id="team_sales", owner_id="u6", source_issue_id="i1")
    )
    await accepted(
        session, TODO_SQL, **todo(team_id="team_sales", owner_id="u6", source_issue_id="i8")
    )


async def test_a_solved_issue_has_a_resolution_note(session: AsyncSession) -> None:
    solve = "UPDATE issues SET solved_at = :now WHERE id = 'i1'"
    await rejected(session, solve, now=NOW)  # solved without a note
    await rejected(
        session,
        "UPDATE issues SET solved_at = :now, resolution_note = '   ' WHERE id = 'i1'",
        now=NOW,
    )  # solved with a blank note
    await rejected(
        session, "UPDATE issues SET resolution_note = 'Done' WHERE id = 'i1'"
    )  # a note without being solved
    await accepted(
        session,
        "UPDATE issues SET solved_at = :now, resolution_note = 'Done' WHERE id = 'i1'",
        now=NOW,
    )


async def test_issue_source_measurable_belongs_to_the_same_team(session: AsyncSession) -> None:
    # m1 is a team_lead measurable.
    await rejected(
        session,
        ISSUE_SQL,
        **issue(
            team_id="team_sales",
            owner_id="u6",
            source_measurable_id="m1",
            source_week_start=date(2026, 11, 2),
        ),
    )


async def test_an_issue_has_at_most_one_source(session: AsyncSession) -> None:
    error = await rejected(
        session,
        ISSUE_SQL,
        **issue(
            source_measurable_id="m1", source_week_start=date(2026, 11, 2), source_rock_id="r2"
        ),
    )
    assert "ck_issues_one_source" in str(error.orig)
    error = await rejected(session, ISSUE_SQL, **issue(source_rock_id="r2", source_todo_id="t12"))
    assert "ck_issues_one_source" in str(error.orig)


async def test_one_open_issue_per_rock_and_per_todo(session: AsyncSession) -> None:
    # An Issue made from the off-track Rock r2...
    await accepted(session, ISSUE_SQL, **issue(source_rock_id="r2"))
    # ...blocks a second unsolved one...
    await rejected(session, ISSUE_SQL, **issue(id="i91", source_rock_id="r2"))
    # ...until the first is solved (with a note, as the database requires).
    await accepted(
        session,
        "UPDATE issues SET solved_at = :now, resolution_note = 'Done' WHERE id = 'i90'",
        now=NOW,
    )
    await accepted(session, ISSUE_SQL, **issue(id="i91", source_rock_id="r2"))

    # The same for the overdue To-Do t12.
    await accepted(session, ISSUE_SQL, **issue(id="i92", source_todo_id="t12"))
    await rejected(session, ISSUE_SQL, **issue(id="i93", source_todo_id="t12"))
    await accepted(
        session,
        "UPDATE issues SET solved_at = :now, resolution_note = 'Done' WHERE id = 'i92'",
        now=NOW,
    )
    await accepted(session, ISSUE_SQL, **issue(id="i93", source_todo_id="t12"))


async def test_issue_source_rock_and_todo_belong_to_the_same_team(session: AsyncSession) -> None:
    # r2 and t12 are team_lead rows; this issue belongs to team_sales.
    error = await rejected(
        session, ISSUE_SQL, **issue(team_id="team_sales", owner_id="u6", source_rock_id="r2")
    )
    assert "fk_issues_source_rock" in str(error.orig)
    error = await rejected(
        session, ISSUE_SQL, **issue(team_id="team_sales", owner_id="u6", source_todo_id="t12")
    )
    assert "fk_issues_source_todo" in str(error.orig)


async def test_between_goal_has_min_at_most_max(session: AsyncSession) -> None:
    await rejected(session, MEASURABLE_SQL, id="m90", goal_min=Decimal(5), goal_max=Decimal(1))
    await accepted(session, MEASURABLE_SQL, id="m90", goal_min=Decimal(1), goal_max=Decimal(5))


async def test_meeting_attendance_and_ratings_follow_the_roles(session: AsyncSession) -> None:
    # u8 (team_ops) did not attend mt1, so a rating by u8 has no attendee row to point at.
    await rejected(session, RATING_SQL, meeting_id="mt1", user_id="u8", rating=5, rated_at=NOW)

    await accepted(session, MEETING_SQL, **meeting())  # a live team_lead meeting
    # Observers may join a meeting...
    await accepted(session, ATTENDEE_SQL, meeting_id="mt90", user_id="u5", joined_at=NOW)
    # ...but may not rate it.
    error = await rejected(
        session, RATING_SQL, meeting_id="mt90", user_id="u5", rating=5, rated_at=NOW
    )
    assert "rater u5 is an observer" in str(error.orig)
    # And someone from another team may not join.
    error = await rejected(session, ATTENDEE_SQL, meeting_id="mt90", user_id="u8", joined_at=NOW)
    assert "attendee u8 is not a member of team team_lead" in str(error.orig)


async def test_issue_title_is_not_blank(session: AsyncSession) -> None:
    await rejected(session, ISSUE_SQL, **issue(title="   "))


async def test_new_rows_continue_the_seed_ids(session: AsyncSession) -> None:
    """The seed holds i1..i9, t1..t41 and mt1..mt2: the next ids carry on from there."""
    issue_id = await session.scalar(
        text(
            "INSERT INTO issues (team_id, title, owner_id, created_at) "
            "VALUES ('team_lead', 'New', 'u2', :now) RETURNING id"
        ),
        {"now": NOW},
    )
    todo_id = await session.scalar(
        text(
            "INSERT INTO todos (team_id, title, owner_id, due_date, created_at) "
            "VALUES ('team_lead', 'New', 'u2', :due, :now) RETURNING id"
        ),
        {"due": date(2026, 11, 18), "now": NOW},
    )
    meeting_id = await session.scalar(
        text(
            "INSERT INTO meetings (team_id, facilitator_id, started_at, current_section, "
            "section_started_at) VALUES ('team_lead', 'u2', :now, 'scorecard', :now) "
            "RETURNING id"
        ),
        {"now": NOW},
    )
    assert (issue_id, todo_id, meeting_id) == ("i10", "t42", "mt3")


# ------------------------------------------------------------------------- audit events

AUDIT_SQL = """
    INSERT INTO audit_events (team_id, actor_id, at, action, target_type, target_id, details)
    VALUES (:team_id, :actor_id, :at, :action, :target_type, :target_id, :details)
"""


def audit_event(**overrides: Any) -> dict[str, Any]:
    """Parameters of a valid team_lead event by u2, with any field overridden.

    The id is left out: it is GENERATED ALWAYS, so only the database can assign it.
    """
    params: dict[str, Any] = {
        "team_id": "team_lead",
        "actor_id": "u2",
        "at": NOW,
        "action": "score.set",
        "target_type": "score",
        "target_id": "m1:2026-11-09",
        "details": "{}",
    }
    params.update(overrides)
    return params


async def test_audit_event_shape_is_checked(session: AsyncSession) -> None:
    await rejected(session, AUDIT_SQL, **audit_event(action="ScoreSet"))  # not ^[a-z]+\.[a-z_]+$
    await rejected(session, AUDIT_SQL, **audit_event(action="score"))  # no dot, no kind shape
    await rejected(session, AUDIT_SQL, **audit_event(target_type="rock"))  # not an audited kind
    await rejected(session, AUDIT_SQL, **audit_event(target_id="   "))  # a blank target
    await accepted(session, AUDIT_SQL, **audit_event())  # details default to {}
    await accepted(
        session,
        AUDIT_SQL,
        **audit_event(action="issue.priority_set", target_type="issue", target_id="i1"),
    )


async def test_audit_events_refuse_update_and_delete(session: AsyncSession) -> None:
    await accepted(session, AUDIT_SQL, **audit_event())
    for statement in ("UPDATE audit_events SET action = 'x.y'", "DELETE FROM audit_events"):
        with pytest.raises(DBAPIError) as error:
            async with session.begin_nested():  # SAVEPOINT, so the session stays usable
                await session.execute(text(statement))
        assert "append-only" in str(error.value.orig)


async def test_truncate_all_empties_audit_events(session: AsyncSession) -> None:
    """`make reset` clears history too: the append-only trigger fires no TRUNCATE trigger."""
    await accepted(session, AUDIT_SQL, **audit_event())
    assert await session.scalar(text("SELECT count(*) FROM audit_events")) == 1
    await truncate_all(session)
    assert await session.scalar(text("SELECT count(*) FROM audit_events")) == 0
