"""Make it an Issue under concurrent clicks: the partial unique indexes allow exactly one."""

import asyncio

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Issue

ROCK_URL = "/api/teams/team_lead/rocks/{rock}/issue"
TODO_URL = "/api/teams/team_lead/todos/{todo}/issue"


async def click_all(client_as, url: str) -> list[httpx.Response]:
    """Four people, five clicks each, all at once."""
    clients = [await client_as(user) for user in ("u1", "u2", "u3", "u4")]
    return await asyncio.gather(*(c.post(url) for c in clients for _ in range(5)))


async def unsolved_source_issue(session: AsyncSession, source_column, source_id: str) -> int:
    return await session.scalar(
        select(func.count())
        .select_from(Issue)
        .where(source_column == source_id, Issue.solved_at.is_(None))
    )


async def test_twenty_concurrent_clicks_on_a_rock_create_exactly_one_issue(client_as, session):
    responses = await click_all(client_as, ROCK_URL.format(rock="r2"))

    assert len(responses) == 20
    assert sorted(r.status_code for r in responses) == [200] * 19 + [201]
    ids = {r.json()["id"] for r in responses}
    assert len(ids) == 1
    assert await unsolved_source_issue(session, Issue.source_rock_id, "r2") == 1


async def test_twenty_concurrent_clicks_on_a_todo_create_exactly_one_issue(client_as, session):
    responses = await click_all(client_as, TODO_URL.format(todo="t12"))

    assert len(responses) == 20
    assert sorted(r.status_code for r in responses) == [200] * 19 + [201]
    ids = {r.json()["id"] for r in responses}
    assert len(ids) == 1
    assert await unsolved_source_issue(session, Issue.source_todo_id, "t12") == 1
