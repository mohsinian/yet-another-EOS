"""Rocks: the current quarter, computed status and progress, and the next-quarter empty list."""

from datetime import UTC, datetime

import httpx

from app.clock import FixedClock


async def rocks(client: httpx.AsyncClient) -> list[dict]:
    response = await client.get("/api/teams/team_lead/rocks")
    assert response.status_code == 200, response.text
    return response.json()


async def test_current_quarter_rocks_with_computed_status_and_progress(client_as):
    client = await client_as("u2")
    listed = await rocks(client)
    assert [(r["id"], r["status"], r["progress_percent"]) for r in listed] == [
        ("r1", "on_track", 33),
        ("r2", "off_track", 13),
        ("r3", "complete", 100),
        ("r4", "off_track", 0),
        ("r5", "on_track", 0),
    ]


async def test_owner_status_is_kept_and_overdue_milestones_flag_the_rock(client_as):
    client = await client_as("u2")
    r2 = next(r for r in await rocks(client) if r["id"] == "r2")
    assert r2["set_status"] == "on_track"
    assert r2["status"] == "off_track"  # ms5 is past due
    assert len(r2["milestones"]) == 8
    milestones = {m["id"]: m for m in r2["milestones"]}
    assert milestones["ms5"]["past_due"] is True
    assert milestones["ms4"]["past_due"] is False  # done


async def test_milestone_due_today_is_not_past_due(client_as):
    client = await client_as("u2")
    r1 = next(r for r in await rocks(client) if r["id"] == "r1")
    milestones = {m["id"]: m for m in r1["milestones"]}
    assert milestones["ms2"]["due_date"] == "2026-11-11"
    assert milestones["ms2"]["past_due"] is False


async def test_next_quarter_has_no_rocks(client_as, clock: FixedClock):
    client = await client_as("u2")
    clock.set(datetime(2027, 1, 5, 15, 0, tzinfo=UTC))
    assert await rocks(client) == []
