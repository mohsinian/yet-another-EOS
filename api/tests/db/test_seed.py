"""The seed loader against the migrated database: counts, idempotence, reset and exact values."""

from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Issue, Measurable, Score, Todo
from app.seed import apply_seed, read_seed, truncate_all

EXPECTED_COUNTS = {
    "companies": 1,
    "teams": 3,
    "users": 9,
    "memberships": 11,
    "measurables": 7,
    "scores": 83,
    "rocks": 7,
    "milestones": 12,
    "issues": 9,
    "todos": 20,
    "meetings": 2,
    "meeting_attendees": 10,
    "meeting_ratings": 7,
}


async def count_rows(session: AsyncSession, table: str) -> int:
    return await session.scalar(text(f"SELECT count(*) FROM {table}"))


async def all_counts(session: AsyncSession) -> dict[str, int]:
    return {table: await count_rows(session, table) for table in EXPECTED_COUNTS}


async def test_seeded_row_counts(session: AsyncSession) -> None:
    assert await all_counts(session) == EXPECTED_COUNTS


async def test_seeding_again_inserts_nothing(session: AsyncSession) -> None:
    inserted = await apply_seed(session, read_seed())
    assert set(inserted.values()) == {0}
    assert await all_counts(session) == EXPECTED_COUNTS


async def test_a_plain_seed_does_not_bring_back_a_deleted_row(session: AsyncSession) -> None:
    # Clearing a score deletes its row, and the API runs the seed on every start.
    await session.execute(
        text("DELETE FROM scores WHERE measurable_id = 'm1' AND week_start = '2026-11-02'")
    )

    inserted = await apply_seed(session, read_seed())

    assert set(inserted.values()) == {0}
    assert await session.get(Score, ("m1", date(2026, 11, 2))) is None


async def test_a_plain_seed_fills_an_empty_database(session: AsyncSession) -> None:
    await truncate_all(session)

    assert await apply_seed(session, read_seed()) == EXPECTED_COUNTS
    assert await all_counts(session) == EXPECTED_COUNTS


async def test_edits_survive_a_plain_seed_and_reset_restores_them(session: AsyncSession) -> None:
    await session.execute(
        text(
            "UPDATE issues SET solved_at = '2026-11-10T10:00:00Z', resolution_note = 'Done' "
            "WHERE id = 'i1'"
        )
    )

    await apply_seed(session, read_seed())
    solved_at = await session.scalar(text("SELECT solved_at FROM issues WHERE id = 'i1'"))
    assert solved_at == datetime(2026, 11, 10, 10, 0, tzinfo=UTC)

    await apply_seed(session, read_seed(), reset=True)
    assert await all_counts(session) == EXPECTED_COUNTS
    assert await session.scalar(text("SELECT solved_at FROM issues WHERE id = 'i1'")) is None


async def test_exact_seeded_values(session: AsyncSession) -> None:
    score = await session.get(Score, ("m2", date(2026, 9, 7)))
    assert score is not None
    assert score.value == Decimal("3.0")

    issue = await session.get(Issue, "i5")
    assert issue is not None
    assert (issue.source_measurable_id, issue.source_week_start) == ("m1", date(2026, 11, 2))

    todo = await session.get(Todo, "t28")
    assert todo is not None
    assert todo.done_at == datetime(2026, 11, 9, 5, 59, tzinfo=UTC)

    measurable = await session.get(Measurable, "m3")
    assert measurable is not None
    assert measurable.goal_type == "between"
    assert (measurable.goal_min, measurable.goal_max) == (Decimal(2), Decimal(4))
