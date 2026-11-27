"""To-Dos: open/done/all lists, created_since, completion rate, and done/undo."""

from datetime import UTC, datetime

import httpx

from app.clock import FixedClock
from tests.helpers import assert_error


async def todos(client: httpx.AsyncClient, query: str = "") -> list[dict]:
    response = await client.get(f"/api/teams/team_lead/todos{query}")
    assert response.status_code == 200, response.text
    return response.json()


async def test_open_todos_by_due_date_with_overdue_flags(client_as):
    client = await client_as("u2")
    open_todos = await todos(client)
    assert [t["id"] for t in open_todos] == ["t12", "t31", "t30", "t32"]
    assert [t["overdue"] for t in open_todos] == [True, True, False, False]


async def test_done_todos_newest_first(client_as):
    client = await client_as("u2")
    done = await todos(client, "?status=done")
    assert [t["id"] for t in done][:2] == ["t29", "t28"]


async def test_source_issue_is_joined(client_as):
    client = await client_as("u2")
    t30 = next(t for t in await todos(client) if t["id"] == "t30")
    assert t30["source_issue"] == {"id": "i6", "title": "Payroll runs, week of Oct 26"}


async def test_all_with_created_since_keeps_recent_todos(client_as):
    client = await client_as("u2")
    recent = await todos(client, "?status=all&created_since=2026-11-04T15:00:00Z")
    assert [t["id"] for t in recent] == ["t30", "t32"]


async def test_created_since_must_be_timezone_aware(client_as):
    client = await client_as("u2")
    response = await client.get(
        "/api/teams/team_lead/todos", params={"created_since": "2026-11-04T15:00:00"}
    )
    assert_error(response, 422, "validation_error")


async def test_unknown_status_is_422(client_as):
    client = await client_as("u2")
    assert_error(
        await client.get("/api/teams/team_lead/todos?status=later"), 422, "validation_error"
    )


async def test_completion_for_the_last_closed_week_by_default(client_as):
    client = await client_as("u2")
    response = await client.get("/api/teams/team_lead/todos/completion")
    assert response.status_code == 200, response.text
    assert response.json() == {
        "week_start": "2026-11-02",
        "target_percent": 90,
        "completion": {"due": 10, "done": 9, "rate_percent": 90, "meets_target": True},
    }


async def test_completion_rounds_half_up_and_misses_the_target(client_as):
    client = await client_as("u2")
    response = await client.get("/api/teams/team_lead/todos/completion?week_start=2026-10-26")
    assert response.json()["completion"] == {
        "due": 3,
        "done": 2,
        "rate_percent": 67,
        "meets_target": False,
    }


async def test_completion_is_null_when_nothing_was_due(client_as):
    client = await client_as("u2")
    response = await client.get("/api/teams/team_lead/todos/completion?week_start=2026-09-21")
    assert response.status_code == 200
    assert response.json()["completion"] is None


async def test_completion_week_must_be_a_monday(client_as):
    client = await client_as("u2")
    response = await client.get("/api/teams/team_lead/todos/completion?week_start=2026-11-03")
    assert_error(response, 422, "validation_error")


async def test_marking_done_keeps_the_first_done_time(client_as, clock: FixedClock):
    client = await client_as("u2")
    url = "/api/teams/team_lead/todos/t12"
    done = await client.patch(url, json={"done": True})
    assert done.status_code == 200, done.text
    assert done.json()["done_at"] == "2026-11-11T15:00:00Z"
    assert done.json()["overdue"] is False

    clock.advance(minutes=1)
    again = await client.patch(url, json={"done": True})
    assert again.json()["done_at"] == "2026-11-11T15:00:00Z"


async def test_marking_done_a_todo_created_after_app_now_is_a_clear_conflict(
    client_as, clock: FixedClock
):
    clock.set(datetime(2026, 10, 25, 20, 59, tzinfo=UTC))  # t12 was created at 21:00
    client = await client_as("u2")
    response = await client.patch("/api/teams/team_lead/todos/t12", json={"done": True})
    assert_error(response, 409, "conflict")
    assert "APP_NOW" in response.json()["error"]["message"]


async def test_undoing_clears_done_at_and_overdue_returns(client_as):
    client = await client_as("u2")
    url = "/api/teams/team_lead/todos/t12"
    await client.patch(url, json={"done": True})
    undone = await client.patch(url, json={"done": False})
    assert undone.status_code == 200, undone.text
    assert undone.json()["done_at"] is None
    assert undone.json()["overdue"] is True


async def test_todo_update_is_team_scoped_and_strict(client_as):
    client = await client_as("u2")
    other_team = await client.patch("/api/teams/team_lead/todos/t40", json={"done": True})
    assert_error(other_team, 404, "not_found")
    empty = await client.patch("/api/teams/team_lead/todos/t12", json={})
    assert_error(empty, 422, "validation_error")


async def test_observer_cannot_tick_todos(client_as):
    client = await client_as("u5")
    response = await client.patch("/api/teams/team_lead/todos/t12", json={"done": True})
    assert_error(response, 403, "forbidden")
