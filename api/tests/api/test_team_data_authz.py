"""Authorization for every team-data endpoint: signed-out, outsider, observer, and admin cases."""

import httpx
import pytest

T = "/api/teams/team_lead"

# (method, path, JSON body or None) for every team-data endpoint (spec 2a plus the bonus
# Make it an Issue from a Rock or a To-Do), on Leadership ids. The admin-only audit log has
# its own tests (test_audit.py).
ENDPOINTS = [
    ("GET", f"{T}/scorecard", None),
    ("PUT", f"{T}/measurables/m1/scores/2026-10-26", {"value": 9}),
    ("POST", f"{T}/measurables/m1/scores/2026-10-26/issue", None),
    ("GET", f"{T}/issues", None),
    ("POST", f"{T}/issues", {"title": "Authz check"}),
    ("PATCH", f"{T}/issues/i3", {"priority": 2}),
    ("POST", f"{T}/issues/i3/solve", {"resolution_note": "Authz check"}),
    ("POST", f"{T}/issues/i3/todos", {"title": "Authz check", "owner_id": "u4"}),
    ("GET", f"{T}/todos", None),
    ("GET", f"{T}/todos/completion", None),
    ("PATCH", f"{T}/todos/t12", {"done": True}),
    ("GET", f"{T}/rocks", None),
    ("POST", f"{T}/rocks/r2/issue", None),
    ("POST", f"{T}/todos/t12/issue", None),
]
WRITES = [e for e in ENDPOINTS if e[0] != "GET"]
READS = [e for e in ENDPOINTS if e[0] == "GET"]


async def call(client: httpx.AsyncClient, method: str, path: str, body):
    return await client.request(method, path, json=body)


@pytest.mark.parametrize(("method", "path", "body"), ENDPOINTS)
async def test_signed_out_is_401(client_as, method, path, body):
    client = await client_as(None)
    response = await call(client, method, path, body)
    assert response.status_code == 401, response.text
    assert response.json()["error"]["code"] == "unauthenticated"


@pytest.mark.parametrize(("method", "path", "body"), ENDPOINTS)
async def test_outsider_is_403_even_for_reads(client_as, method, path, body):
    # u6 is a Sales member only, so Leadership is another team's data.
    client = await client_as("u6")
    response = await call(client, method, path, body)
    assert response.status_code == 403, response.text
    assert response.json()["error"]["code"] == "forbidden"


@pytest.mark.parametrize(("method", "path", "body"), READS)
async def test_observer_can_read_every_get(client_as, method, path, body):
    client = await client_as("u5")
    response = await call(client, method, path, body)
    assert response.status_code == 200, response.text


@pytest.mark.parametrize(("method", "path", "body"), WRITES)
async def test_observer_write_is_refused(client_as, method, path, body):
    client = await client_as("u5")
    response = await call(client, method, path, body)
    assert response.status_code == 403, response.text
    assert response.json()["error"]["code"] == "forbidden"


async def test_admin_outside_a_team_can_read_it_and_create_issues(client_as):
    # u1 is an admin who is not seeded into Operations, but admins can open every team.
    client = await client_as("u1")
    scorecard = await client.get("/api/teams/team_ops/scorecard")
    assert scorecard.status_code == 200, scorecard.text
    created = await client.post("/api/teams/team_ops/issues", json={"title": "Admin check"})
    assert created.status_code == 201, created.text


@pytest.mark.parametrize(("method", "path", "body"), WRITES)
async def test_admin_can_make_every_change(client_as, method, path, body):
    # Admins can do everything a Team Member can (u1 is the seeded admin).
    client = await client_as("u1")
    response = await call(client, method, path, body)
    assert response.status_code in (200, 201), response.text
