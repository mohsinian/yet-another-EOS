"""Issues: list order, create, priority (If-Match), solve, team scoping, and To-Dos from one."""

from datetime import UTC, datetime

import httpx

from app.clock import FixedClock
from tests.helpers import assert_error


async def ids(client: httpx.AsyncClient, status: str = "open", team: str = "team_lead") -> list:
    response = await client.get(f"/api/teams/{team}/issues", params={"status": status})
    assert response.status_code == 200, response.text
    return [i["id"] for i in response.json()]


async def test_open_issues_are_in_meeting_order(client_as):
    client = await client_as("u2")
    assert await ids(client) == ["i2", "i1", "i5", "i3", "i4"]


async def test_solved_issues_newest_solve_first(client_as):
    client = await client_as("u2")
    assert await ids(client, "solved") == ["i6", "i7"]


async def test_default_status_is_open(client_as):
    client = await client_as("u2")
    response = await client.get("/api/teams/team_lead/issues")
    assert [i["id"] for i in response.json()] == ["i2", "i1", "i5", "i3", "i4"]


async def test_unknown_status_is_422(client_as):
    client = await client_as("u2")
    assert_error(
        await client.get("/api/teams/team_lead/issues", params={"status": "all"}),
        422,
        "validation_error",
    )


async def test_source_is_filled_from_the_measurable(client_as):
    client = await client_as("u2")
    issues = {i["id"]: i for i in (await client.get("/api/teams/team_lead/issues")).json()}
    assert issues["i5"]["source"] == {
        "kind": "scorecard",
        "measurable_id": "m1",
        "measurable_name": "New deals closed",
        "week_start": "2026-11-02",
    }
    assert issues["i1"]["source"] is None


async def test_create_strips_title_and_owns_it(client_as):
    client = await client_as("u2")
    response = await client.post(
        "/api/teams/team_lead/issues",
        json={"title": "  Pricing page is confusing  ", "priority": 3},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["title"] == "Pricing page is confusing"
    assert body["owner"]["id"] == "u2"
    assert body["priority"] == 3
    assert body["version"] == 1


async def test_create_rejects_bad_input(client_as):
    client = await client_as("u2")
    url = "/api/teams/team_lead/issues"
    assert_error(
        await client.post(url, json={"title": "x", "priority": 6}), 422, "validation_error"
    )
    assert_error(await client.post(url, json={"title": "   "}), 422, "validation_error")
    assert_error(await client.post(url, json={"title": "x" * 201}), 422, "validation_error")
    assert_error(
        await client.post(url, json={"title": "x", "colour": "red"}), 422, "validation_error"
    )


async def test_priority_change_reorders_the_open_list(client_as):
    client = await client_as("u2")
    url = "/api/teams/team_lead/issues/i4"
    raised = await client.patch(url, json={"priority": 5})
    assert raised.status_code == 200, raised.text
    assert await ids(client) == ["i4", "i2", "i1", "i5", "i3"]

    cleared = await client.patch(url, json={"priority": None})
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["priority"] is None
    assert await ids(client) == ["i2", "i1", "i5", "i3", "i4"]


async def test_priority_with_a_stale_if_match_is_412(client_as):
    client = await client_as("u2")
    url = "/api/teams/team_lead/issues/i4"
    stale = await client.patch(url, json={"priority": 2}, headers={"If-Match": "0"})
    assert_error(stale, 412, "precondition_failed")
    assert stale.json()["error"]["details"]["current"]["id"] == "i4"
    assert stale.json()["error"]["details"]["current"]["version"] == 1

    current = await client.patch(url, json={"priority": 2}, headers={"If-Match": "1"})
    assert current.status_code == 200, current.text
    assert current.json()["version"] == 2


async def test_priority_key_is_required_and_bounded(client_as):
    client = await client_as("u2")
    url = "/api/teams/team_lead/issues/i4"
    assert_error(await client.patch(url, json={}), 422, "validation_error")
    assert_error(await client.patch(url, json={"priority": 0}), 422, "validation_error")


async def test_solve_stores_the_stripped_note_and_moves_the_issue(client_as):
    client = await client_as("u2")
    response = await client.post(
        "/api/teams/team_lead/issues/i1/solve",
        json={"resolution_note": "  Hired two people  "},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["solved_at"] is not None
    assert body["resolution_note"] == "Hired two people"

    assert "i1" in await ids(client, "solved")
    assert "i1" not in await ids(client)


async def test_solving_an_issue_created_after_app_now_is_a_clear_conflict(
    client_as, clock: FixedClock
):
    # The week-flip APP_NOW (Mon 2026-11-09 05:59:59 UTC) is before seeded i5 was created.
    clock.set(datetime(2026, 11, 9, 5, 59, 59, tzinfo=UTC))
    client = await client_as("u2")
    response = await client.post(
        "/api/teams/team_lead/issues/i5/solve", json={"resolution_note": "Done"}
    )
    assert_error(response, 409, "conflict")
    assert "APP_NOW" in response.json()["error"]["message"]


async def test_solve_rejects_empty_notes(client_as):
    client = await client_as("u2")
    url = "/api/teams/team_lead/issues/i2/solve"
    assert_error(await client.post(url, json={"resolution_note": ""}), 422, "validation_error")
    assert_error(await client.post(url, json={"resolution_note": "   "}), 422, "validation_error")
    assert_error(await client.post(url, json={}), 422, "validation_error")


async def test_solved_issues_cannot_be_solved_or_changed_again(client_as):
    client = await client_as("u2")
    await client.post("/api/teams/team_lead/issues/i1/solve", json={"resolution_note": "Done"})
    again = await client.post(
        "/api/teams/team_lead/issues/i1/solve", json={"resolution_note": "Done"}
    )
    assert_error(again, 409, "conflict")
    changed = await client.patch("/api/teams/team_lead/issues/i1", json={"priority": 1})
    assert_error(changed, 409, "conflict")


async def test_another_teams_issue_is_404(client_as):
    client = await client_as("u2")  # a member of both teams
    response = await client.patch("/api/teams/team_sales/issues/i1", json={"priority": 2})
    assert_error(response, 404, "not_found")


async def test_add_a_todo_to_an_issue(client_as):
    client = await client_as("u2")
    response = await client.post(
        "/api/teams/team_lead/issues/i3/todos",
        json={"title": "Draft weekend rota", "owner_id": "u4"},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["due_date"] == "2026-11-18"
    assert body["source_issue"] == {"id": "i3", "title": "Support coverage on weekends"}
    assert body["owner"] == {"id": "u4", "name": "Dana Diaz"}
    assert body["overdue"] is False


async def test_todo_owner_must_be_able_to_own_todos(client_as):
    client = await client_as("u2")
    url = "/api/teams/team_lead/issues/i3/todos"
    observer = await client.post(url, json={"title": "x", "owner_id": "u5"})
    assert_error(observer, 422, "validation_error")
    outsider = await client.post(url, json={"title": "x", "owner_id": "u6"})
    assert_error(outsider, 422, "validation_error")


async def test_an_admin_can_own_todos_in_any_team(client_as):
    client = await client_as("u1")
    response = await client.post(
        "/api/teams/team_sales/issues/i8/todos",
        json={"title": "Audit ad sources", "owner_id": "u1"},
    )
    assert response.status_code == 201, response.text
