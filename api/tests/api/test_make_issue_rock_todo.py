"""Make it an Issue: from an off-track Rock or an overdue To-Do, one Issue per source."""

from datetime import UTC, datetime

from sqlalchemy import text

from tests.helpers import assert_error

ROCK_URL = "/api/teams/team_lead/rocks/{rock}/issue"
TODO_URL = "/api/teams/team_lead/todos/{todo}/issue"


async def test_creates_an_issue_from_an_off_track_rock_then_returns_the_same_one(client_as):
    client = await client_as("u2")
    url = ROCK_URL.format(rock="r2")

    created = await client.post(url)
    assert created.status_code == 201, created.text
    issue = created.json()
    assert issue["title"] == "Hire VP of Sales, off track"
    assert issue["owner"] == {"id": "u2", "name": "Blake Brooks"}
    assert issue["priority"] is None
    assert issue["source"] == {"kind": "rock", "rock_id": "r2", "rock_title": "Hire VP of Sales"}
    assert issue["created_at"] == "2026-11-11T15:00:00Z"

    again = await client.post(url)
    assert again.status_code == 200, again.text
    assert again.json()["id"] == issue["id"]

    rocks = (await client.get("/api/teams/team_lead/rocks")).json()
    by_id = {rock["id"]: rock for rock in rocks}
    assert by_id["r2"]["open_issue_id"] == issue["id"]
    assert by_id["r1"]["open_issue_id"] is None


async def test_a_solved_rock_issue_lets_the_rock_become_a_new_issue(client_as):
    client = await client_as("u2")
    url = ROCK_URL.format(rock="r2")
    created = await client.post(url)
    assert created.status_code == 201, created.text
    solved = await client.post(
        f"/api/teams/team_lead/issues/{created.json()['id']}/solve",
        json={"resolution_note": "Shortlist agreed"},
    )
    assert solved.status_code == 200, solved.text

    rocks = (await client.get("/api/teams/team_lead/rocks")).json()
    assert next(rock for rock in rocks if rock["id"] == "r2")["open_issue_id"] is None

    new = await client.post(url)
    assert new.status_code == 201, new.text
    assert new.json()["id"] != created.json()["id"]


async def test_only_off_track_rocks_can_become_issues(client_as):
    client = await client_as("u2")
    on_track = await client.post(ROCK_URL.format(rock="r1"))
    assert_error(on_track, 422, "validation_error")
    complete = await client.post(ROCK_URL.format(rock="r3"))
    assert_error(complete, 422, "validation_error")


async def test_a_rock_from_an_earlier_quarter_cannot_become_an_issue(client_as, clock):
    # At 2027-01-05 the page lists Q1 2027 Rocks; r2 (Q4 2026) is still computed off track.
    clock.set(datetime(2027, 1, 5, 15, 0, tzinfo=UTC))
    client = await client_as("u2")
    response = await client.post("/api/teams/team_lead/rocks/r2/issue")
    assert_error(response, 422, "validation_error")
    assert "current quarter" in response.json()["error"]["message"]


async def test_rock_issues_are_team_scoped_and_follow_the_roles(client_as):
    lead = await client_as("u2")  # u2 is a member of team_sales too
    other_team = await lead.post(ROCK_URL.format(rock="r6"))
    assert_error(other_team, 404, "not_found")
    observer = await client_as("u5")
    assert_error(await observer.post(ROCK_URL.format(rock="r2")), 403, "forbidden")
    outsider = await client_as("u6")  # a team_sales member, not in team_lead
    assert_error(await outsider.post(ROCK_URL.format(rock="r2")), 403, "forbidden")


async def test_creates_an_issue_from_an_overdue_todo_then_returns_the_same_one(client_as):
    client = await client_as("u3")
    url = TODO_URL.format(todo="t12")

    created = await client.post(url)
    assert created.status_code == 201, created.text
    issue = created.json()
    assert issue["title"] == "Publish hiring ad, overdue"
    assert issue["owner"] == {"id": "u3", "name": "Casey Cho"}
    assert issue["priority"] is None
    assert issue["source"] == {"kind": "todo", "todo_id": "t12", "todo_title": "Publish hiring ad"}
    assert issue["created_at"] == "2026-11-11T15:00:00Z"

    again = await client.post(url)
    assert again.status_code == 200, again.text
    assert again.json()["id"] == issue["id"]

    todos = (await client.get("/api/teams/team_lead/todos")).json()
    by_id = {todo["id"]: todo for todo in todos}
    assert by_id["t12"]["open_issue_id"] == issue["id"]
    assert by_id["t31"]["open_issue_id"] is None


async def test_the_second_overdue_todo_becomes_its_own_issue(client_as):
    client = await client_as("u2")
    first = await client.post(TODO_URL.format(todo="t12"))
    assert first.status_code == 201, first.text
    second = await client.post(TODO_URL.format(todo="t31"))
    assert second.status_code == 201, second.text
    assert second.json()["id"] != first.json()["id"]
    assert second.json()["source"] == {
        "kind": "todo",
        "todo_id": "t31",
        "todo_title": "Send portal beta invites",
    }


async def test_a_solved_todo_issue_lets_the_todo_become_a_new_issue(client_as):
    client = await client_as("u2")
    url = TODO_URL.format(todo="t12")
    created = await client.post(url)
    assert created.status_code == 201, created.text
    solved = await client.post(
        f"/api/teams/team_lead/issues/{created.json()['id']}/solve",
        json={"resolution_note": "Ad is out"},
    )
    assert solved.status_code == 200, solved.text

    todos = (await client.get("/api/teams/team_lead/todos")).json()
    assert next(todo for todo in todos if todo["id"] == "t12")["open_issue_id"] is None

    new = await client.post(url)
    assert new.status_code == 201, new.text
    assert new.json()["id"] != created.json()["id"]


async def test_only_overdue_todos_can_become_issues(client_as):
    client = await client_as("u2")
    not_overdue = await client.post(TODO_URL.format(todo="t32"))
    assert_error(not_overdue, 422, "validation_error")
    done = await client.post(TODO_URL.format(todo="t20"))
    assert_error(done, 422, "validation_error")


async def test_todo_issues_are_team_scoped_and_follow_the_roles(client_as):
    lead = await client_as("u2")  # u2 is a member of team_sales too
    other_team = await lead.post(TODO_URL.format(todo="t40"))
    assert_error(other_team, 404, "not_found")
    observer = await client_as("u5")
    assert_error(await observer.post(TODO_URL.format(todo="t12")), 403, "forbidden")
    outsider = await client_as("u6")  # a team_sales member, not in team_lead
    assert_error(await outsider.post(TODO_URL.format(todo="t12")), 403, "forbidden")


async def test_a_very_long_todo_title_gives_an_exactly_200_character_issue_title(
    client_as, session
):
    long_title = "x" * 200
    await session.execute(
        text("UPDATE todos SET title = :title WHERE id = 't12'"), {"title": long_title}
    )
    await session.commit()

    client = await client_as("u2")
    response = await client.post(TODO_URL.format(todo="t12"))
    assert response.status_code == 201, response.text
    issue = response.json()
    assert len(issue["title"]) == 200
    assert issue["title"][-10:] == "…, overdue"
    assert issue["source"] == {
        "kind": "todo",
        "todo_id": "t12",
        "todo_title": long_title,
    }
