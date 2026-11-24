"""Scorecard: the 13-week grid, score entry, If-Match lost-update checks and entry rules."""

from datetime import date, timedelta

import httpx

SHORT = {"on_track": "on", "off_track": "off", "pending": "pending"}
WEEKS = [(date(2026, 8, 17) + timedelta(weeks=i)).isoformat() for i in range(13)]


def assert_error(response: httpx.Response, status: int, code: str) -> None:
    assert response.status_code == status, response.text
    assert response.json()["error"]["code"] == code, response.text


def row(body: dict, measurable_id: str) -> dict:
    return next(m for m in body["measurables"] if m["id"] == measurable_id)


def cell(body: dict, measurable_id: str, week: str) -> dict:
    return next(c for c in row(body, measurable_id)["cells"] if c["week_start"] == week)


async def scorecard(client: httpx.AsyncClient, team: str = "team_lead") -> dict:
    response = await client.get(f"/api/teams/{team}/scorecard")
    assert response.status_code == 200, response.text
    return response.json()


async def test_scorecard_has_13_weeks_oldest_first(client_as):
    body = await scorecard(await client_as("u2"))
    assert body["weeks"] == WEEKS
    assert body["current_week"] == "2026-11-09"
    assert body["last_closed_week"] == "2026-11-02"
    assert [m["id"] for m in body["measurables"]] == ["m1", "m2", "m3", "m4", "m5"]
    assert all(len(m["cells"]) == 13 for m in body["measurables"])


async def test_m1_statuses_across_the_13_weeks(client_as):
    body = await scorecard(await client_as("u2"))
    statuses = [SHORT[c["status"]] for c in row(body, "m1")["cells"]]
    assert statuses == [
        "on",
        "on",
        "off",
        "on",
        "on",
        "on",
        "on",
        "off",
        "on",
        "on",
        "off",
        "off",
        "pending",
    ]


async def test_empty_closed_week_is_off_track_and_scored_current_week_is_on(client_as):
    body = await scorecard(await client_as("u2"))
    empty = cell(body, "m5", "2026-10-19")
    assert empty == {
        "week_start": "2026-10-19",
        "value": None,
        "status": "off_track",
        "version": 0,
        "open_issue_id": None,
    }
    current = cell(body, "m5", "2026-11-09")
    assert current["value"] == 520 and current["status"] == "on_track"


async def test_goals_and_boundary_values_are_serialized_as_numbers(client_as):
    body = await scorecard(await client_as("u2"))
    assert row(body, "m3")["goal"] == {"type": "between", "value": None, "min": 2.0, "max": 4.0}
    boundary = cell(body, "m2", "2026-09-07")
    assert boundary["value"] == 3.0 and isinstance(boundary["value"], float)
    assert boundary["status"] == "on_track"


async def test_open_issue_ids_and_seeded_versions(client_as):
    body = await scorecard(await client_as("u2"))
    assert cell(body, "m1", "2026-11-02")["open_issue_id"] == "i5"
    assert cell(body, "m4", "2026-10-26")["open_issue_id"] is None  # i6 is solved
    assert cell(body, "m1", "2026-10-26")["version"] == 1
    assert cell(body, "m5", "2026-10-19")["version"] == 0


async def test_put_score_creates_updates_and_clears(client_as):
    client = await client_as("u2")
    url = "/api/teams/team_lead/measurables/m1/scores/2026-11-09"

    created = await client.put(url, json={"value": 12})
    assert created.status_code == 200, created.text
    assert created.json() == {
        "week_start": "2026-11-09",
        "value": 12.0,
        "status": "on_track",
        "version": 1,
        "open_issue_id": None,
    }

    changed = await client.put(url, json={"value": 9})
    assert changed.json()["status"] == "off_track"
    assert changed.json()["version"] == 2

    cleared = await client.put(url, json={"value": None})
    assert cleared.status_code == 200
    assert cleared.json()["value"] is None
    assert cleared.json()["status"] == "pending"
    assert cleared.json()["version"] == 0


async def test_put_score_rejects_future_weeks_and_non_mondays(client_as):
    client = await client_as("u2")
    future = await client.put(
        "/api/teams/team_lead/measurables/m1/scores/2026-11-16", json={"value": 5}
    )
    assert_error(future, 422, "validation_error")
    assert "future" in future.json()["error"]["message"]
    tuesday = await client.put(
        "/api/teams/team_lead/measurables/m1/scores/2026-11-03", json={"value": 5}
    )
    assert_error(tuesday, 422, "validation_error")


async def test_put_score_for_another_teams_measurable_is_404(client_as):
    client = await client_as("u2")
    response = await client.put(
        "/api/teams/team_lead/measurables/m6/scores/2026-11-02", json={"value": 5}
    )
    assert_error(response, 404, "not_found")


async def test_put_score_rejects_bad_values(client_as):
    client = await client_as("u2")
    url = "/api/teams/team_lead/measurables/m1/scores/2026-11-02"
    for body in ({"value": "NaN"}, {"value": 1e20}, {}):
        assert_error(await client.put(url, json=body), 422, "validation_error")


async def test_if_match_protects_against_lost_updates(client_as):
    client = await client_as("u2")
    url = "/api/teams/team_lead/measurables/m1/scores/2026-10-26"

    fresh = await client.put(url, json={"value": 11}, headers={"If-Match": "1"})
    assert fresh.status_code == 200, fresh.text
    assert fresh.json()["version"] == 2

    stale = await client.put(url, json={"value": 12}, headers={"If-Match": "1"})
    assert_error(stale, 412, "precondition_failed")
    assert stale.json()["error"]["details"]["current"]["version"] == 2
    assert stale.json()["error"]["details"]["current"]["value"] == 11.0

    zero_on_existing = await client.put(url, json={"value": 12}, headers={"If-Match": "0"})
    assert_error(zero_on_existing, 412, "precondition_failed")


async def test_if_match_zero_creates_only_an_empty_cell(client_as):
    client = await client_as("u2")
    url = "/api/teams/team_lead/measurables/m5/scores/2026-10-19"
    created = await client.put(url, json={"value": 510}, headers={"If-Match": "0"})
    assert created.status_code == 200, created.text
    assert created.json()["version"] == 1


async def test_if_match_accepts_quoted_and_weak_forms_and_rejects_garbage(client_as):
    client = await client_as("u2")
    url = "/api/teams/team_lead/measurables/m1/scores/2026-10-26"
    weak = await client.put(url, json={"value": 10}, headers={"If-Match": 'W/"1"'})
    assert weak.status_code == 200, weak.text
    garbage = await client.put(url, json={"value": 10}, headers={"If-Match": "abc"})
    assert_error(garbage, 422, "validation_error")


async def test_if_match_clears_an_existing_score_when_version_matches(client_as):
    client = await client_as("u2")
    url = "/api/teams/team_lead/measurables/m1/scores/2026-10-26"
    cleared = await client.put(url, json={"value": None}, headers={"If-Match": "1"})
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["version"] == 0
    assert cleared.json()["value"] is None


async def test_observer_cannot_enter_scores(client_as):
    client = await client_as("u5")
    response = await client.put(
        "/api/teams/team_lead/measurables/m1/scores/2026-11-02", json={"value": 5}
    )
    assert_error(response, 403, "forbidden")
