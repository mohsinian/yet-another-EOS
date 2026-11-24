"""Make it an Issue under concurrent clicks: the partial unique index allows exactly one Issue."""

import asyncio
from datetime import date

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Issue

CELL_URL = "/api/teams/team_lead/measurables/{m}/scores/{week}/issue"


async def click_all(client_as, url: str) -> list[httpx.Response]:
    """Four people, five clicks each, all at once."""
    clients = [await client_as(user) for user in ("u1", "u2", "u3", "u4")]
    return await asyncio.gather(*(c.post(url) for c in clients for _ in range(5)))


async def unsolved_count(session: AsyncSession, measurable_id: str, week: date) -> int:
    return await session.scalar(
        select(func.count())
        .select_from(Issue)
        .where(
            Issue.source_measurable_id == measurable_id,
            Issue.source_week_start == week,
            Issue.solved_at.is_(None),
        )
    )


async def test_twenty_concurrent_clicks_create_exactly_one_issue(client_as, session):
    responses = await click_all(client_as, CELL_URL.format(m="m1", week="2026-10-26"))

    assert len(responses) == 20
    assert sorted(r.status_code for r in responses) == [200] * 19 + [201]
    ids = {r.json()["id"] for r in responses}
    assert len(ids) == 1
    assert await unsolved_count(session, "m1", date(2026, 10, 26)) == 1


async def test_concurrent_clicks_after_a_solved_issue_create_one_new_issue(client_as, session):
    responses = await click_all(client_as, CELL_URL.format(m="m4", week="2026-10-26"))

    assert sorted(r.status_code for r in responses) == [200] * 19 + [201]
    ids = {r.json()["id"] for r in responses}
    assert len(ids) == 1
    new_id = ids.pop()
    assert new_id != "i6"
    assert await unsolved_count(session, "m4", date(2026, 10, 26)) == 1
