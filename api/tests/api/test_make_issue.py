"""Make it an Issue: from an off-track Scorecard cell, one Issue per Measurable and week."""

import httpx

CELL_URL = "/api/teams/team_lead/measurables/{m}/scores/{week}/issue"


def assert_error(response: httpx.Response, status: int, code: str) -> None:
    assert response.status_code == status, response.text
    assert response.json()["error"]["code"] == code, response.text


async def test_creates_an_issue_then_returns_the_same_one(client_as):
    client = await client_as("u2")
    url = CELL_URL.format(m="m1", week="2026-10-26")

    created = await client.post(url)
    assert created.status_code == 201, created.text
    issue = created.json()
    assert issue["title"] == "New deals closed, week of Oct 26"
    assert issue["owner"] == {"id": "u2", "name": "Blake Brooks"}
    assert issue["priority"] is None
    assert issue["source"] == {
        "measurable_id": "m1",
        "measurable_name": "New deals closed",
        "week_start": "2026-10-26",
    }
    assert issue["created_at"] == "2026-11-11T15:00:00Z"

    again = await client.post(url)
    assert again.status_code == 200, again.text
    assert again.json()["id"] == issue["id"]

    scorecard = (await client.get("/api/teams/team_lead/scorecard")).json()
    m1 = next(m for m in scorecard["measurables"] if m["id"] == "m1")
    cell = next(c for c in m1["cells"] if c["week_start"] == "2026-10-26")
    assert cell["open_issue_id"] == issue["id"]


async def test_existing_seeded_issue_is_returned_with_200(client_as):
    client = await client_as("u2")
    response = await client.post(CELL_URL.format(m="m1", week="2026-11-02"))
    assert response.status_code == 200, response.text
    assert response.json()["id"] == "i5"


async def test_closed_week_with_no_score_becomes_an_issue(client_as):
    client = await client_as("u2")
    response = await client.post(CELL_URL.format(m="m5", week="2026-11-02"))
    assert response.status_code == 201, response.text
    assert response.json()["title"] == "Cash on hand, week of Nov 2"


async def test_only_off_track_cells_can_become_issues(client_as):
    client = await client_as("u2")
    on_track = await client.post(CELL_URL.format(m="m1", week="2026-10-19"))
    assert_error(on_track, 422, "validation_error")
    pending = await client.post(CELL_URL.format(m="m1", week="2026-11-09"))
    assert_error(pending, 422, "validation_error")
    future = await client.post(CELL_URL.format(m="m1", week="2026-11-16"))
    assert_error(future, 422, "validation_error")
    not_monday = await client.post(CELL_URL.format(m="m1", week="2026-11-03"))
    assert_error(not_monday, 422, "validation_error")


async def test_other_team_and_observer_are_refused(client_as):
    lead = await client_as("u2")
    other_team = await lead.post(CELL_URL.format(m="m6", week="2026-11-02"))
    assert_error(other_team, 404, "not_found")
    observer = await client_as("u5")
    refused = await observer.post(CELL_URL.format(m="m1", week="2026-11-02"))
    assert_error(refused, 403, "forbidden")


async def test_a_solved_issue_lets_the_same_cell_become_a_new_issue(client_as):
    client = await client_as("u2")
    url = CELL_URL.format(m="m1", week="2026-10-26")
    created = await client.post(url)
    assert created.status_code == 201, created.text
    solved = await client.post(
        f"/api/teams/team_lead/issues/{created.json()['id']}/solve",
        json={"resolution_note": "Pipeline recovered"},
    )
    assert solved.status_code == 200, solved.text

    new = await client.post(url)
    assert new.status_code == 201, new.text
    assert new.json()["id"] != created.json()["id"]
