"""Who may call each meeting endpoint: no session, an outsider, an observer, and a member."""

import pytest

TEAM = "/api/teams/team_lead"

# (method, path, json body). `{mid}` is a running meeting that u2 started in the test.
READS = [
    ("GET", f"{TEAM}/meetings/active", None),
    ("GET", f"{TEAM}/meetings/{{mid}}", None),
    ("POST", f"{TEAM}/meetings/{{mid}}/join", None),
    ("GET", f"{TEAM}/meetings/mt1/summary", None),
]
WRITES = [
    ("POST", f"{TEAM}/meetings", None),
    ("POST", f"{TEAM}/meetings/{{mid}}/advance", None),
    ("PUT", f"{TEAM}/meetings/{{mid}}/rating", {"rating": 8}),
    ("POST", f"{TEAM}/meetings/{{mid}}/end", None),
]


@pytest.fixture
async def running_meeting(client_as) -> str:
    response = await (await client_as("u2")).post(f"{TEAM}/meetings")
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _send(client, method, path, body, mid):
    url = path.replace("{mid}", mid)
    return client.request(method, url, json=body)


@pytest.mark.parametrize("method, path, body", READS + WRITES)
async def test_no_session_is_401(client_as, running_meeting, method, path, body):
    response = await _send(await client_as(None), method, path, body, running_meeting)
    assert response.status_code == 401, response.text
    assert response.json()["error"]["code"] == "unauthenticated"


@pytest.mark.parametrize("method, path, body", READS + WRITES)
async def test_outsider_u6_is_403_everywhere(client_as, running_meeting, method, path, body):
    response = await _send(await client_as("u6"), method, path, body, running_meeting)
    assert response.status_code == 403, response.text
    assert response.json()["error"]["code"] == "forbidden"


@pytest.mark.parametrize("method, path, body", READS)
async def test_observer_can_read_and_join(client_as, running_meeting, method, path, body):
    response = await _send(await client_as("u5"), method, path, body, running_meeting)
    assert response.status_code == 200, response.text


@pytest.mark.parametrize("method, path, body", WRITES)
async def test_observer_cannot_change_anything(client_as, running_meeting, method, path, body):
    response = await _send(await client_as("u5"), method, path, body, running_meeting)
    assert response.status_code == 403, response.text
    assert response.json()["error"]["code"] == "forbidden"
