"""Sign-in, the session cookie, and the team read/write checks every team route relies on."""

import pytest
from fastapi import Depends

from app.auth import COOKIE_NAME
from app.deps import team_writer
from tests.helpers import assert_error


async def login(client, user_id: str):
    response = await client.post("/api/auth/login", json={"user_id": user_id})
    assert response.status_code == 200, response.text
    return response


# --------------------------------------------------------------------------- sign-in


async def test_login_users_are_public_and_ordered_by_role_then_name(client):
    response = await client.get("/api/auth/users")
    assert response.status_code == 200
    users = response.json()
    assert [u["id"] for u in users] == ["u1", "u2", "u3", "u4", "u6", "u8", "u9", "u5", "u7"]
    blake = users[1]
    assert blake == {
        "id": "u2",
        "name": "Blake Brooks",
        "role": "team_member",
        "teams": [{"id": "team_lead", "name": "Leadership"}, {"id": "team_sales", "name": "Sales"}],
    }


async def test_login_sets_an_httponly_lax_cookie_and_returns_me(client):
    response = await login(client, "u2")
    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{COOKIE_NAME}=")
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Path=/" in cookie
    me = response.json()
    assert me["user"] == {
        "id": "u2",
        "name": "Blake Brooks",
        "email": "blake@acme.test",
        "role": "team_member",
    }
    assert me["company"]["timezone"] == "America/Chicago"
    assert [t["id"] for t in me["teams"]] == ["team_lead", "team_sales"]


async def test_me_after_login(client):
    await login(client, "u6")
    me = (await client.get("/api/me")).json()
    assert me["user"]["id"] == "u6"
    assert [t["id"] for t in me["teams"]] == ["team_sales"]


async def test_admin_can_open_every_team(client):
    me = (await login(client, "u1")).json()
    assert [t["name"] for t in me["teams"]] == ["Leadership", "Operations", "Sales"]


async def test_me_without_a_session_is_401(client):
    assert_error(await client.get("/api/me"), 401, "unauthenticated")


async def test_tampered_cookie_is_401(client):
    await login(client, "u2")
    token = client.cookies.get(COOKIE_NAME)
    client.cookies.set(COOKIE_NAME, token[:-2] + ("AA" if not token.endswith("AA") else "BB"))
    assert_error(await client.get("/api/me"), 401, "unauthenticated")


async def test_cookie_signed_with_another_secret_is_401(client):
    from app.auth import issue_session

    client.cookies.set(COOKIE_NAME, issue_session("u1", "some-other-secret-value"))
    assert_error(await client.get("/api/me"), 401, "unauthenticated")


async def test_login_unknown_user_is_404(client):
    response = await client.post("/api/auth/login", json={"user_id": "nobody"})
    assert_error(response, 404, "not_found")


@pytest.mark.parametrize("body", [{}, {"user_id": ""}, {"user_id": "u1", "role": "admin"}])
async def test_login_rejects_invalid_bodies(client, body):
    assert_error(await client.post("/api/auth/login", json=body), 422, "validation_error")


async def test_mutations_must_send_json(client):
    response = await client.post(
        "/api/auth/login",
        content="user_id=u1",
        headers={"content-type": "application/x-www-form-urlencoded"},
    )
    assert_error(response, 415, "unsupported_media_type")


@pytest.mark.parametrize("fetch_site", ["same-site", "cross-site"])
async def test_writes_from_another_site_are_refused_even_without_a_body(client, fetch_site):
    # A page on another localhost port is "same-site": SameSite=Lax still sends the cookie,
    # and a bodiless POST (start, join, advance, end a meeting) skips the JSON rule.
    await login(client, "u2")
    response = await client.post(
        "/api/teams/team_lead/meetings", headers={"sec-fetch-site": fetch_site}
    )
    assert_error(response, 403, "forbidden")
    assert (await client.get("/api/teams/team_lead/meetings/active")).json() is None


@pytest.mark.parametrize("fetch_site", ["same-origin", None])
async def test_writes_from_the_app_itself_or_a_non_browser_client_pass(client, fetch_site):
    headers = {"sec-fetch-site": fetch_site} if fetch_site else {}
    response = await client.post("/api/auth/login", json={"user_id": "u2"}, headers=headers)
    assert response.status_code == 200, response.text


async def test_reads_from_another_site_are_not_refused(client):
    await login(client, "u2")
    response = await client.get("/api/me", headers={"sec-fetch-site": "cross-site"})
    assert response.status_code == 200, response.text


async def test_logout_clears_the_cookie(client):
    await login(client, "u2")
    response = await client.post("/api/auth/logout")
    assert response.status_code == 204
    assert f"{COOKIE_NAME}=" in response.headers["set-cookie"]
    assert_error(await client.get("/api/me"), 401, "unauthenticated")


# ------------------------------------------------------------------- team access


async def test_member_reads_own_team_with_company_time_context(client):
    await login(client, "u2")
    response = await client.get("/api/teams/team_lead")
    assert response.status_code == 200
    team = response.json()
    assert team["name"] == "Leadership"
    assert team["viewer"] == {"id": "u2", "role": "team_member", "can_write": True}
    assert team["context"] == {
        "now": "2026-11-11T15:00:00Z",
        "timezone": "America/Chicago",
        "today": "2026-11-11",
        "current_week": "2026-11-09",
        "last_closed_week": "2026-11-02",
        "current_quarter": "2026-Q4",
    }
    assert [m["id"] for m in team["members"]] == ["u1", "u2", "u3", "u4", "u5"]
    # owners: the team's admins and team members (observer u5 excluded)
    assert [m["id"] for m in team["owner_candidates"]] == ["u1", "u2", "u3", "u4"]


async def test_team_member_reading_another_team_is_refused(client):
    await login(client, "u6")  # Sales only
    assert_error(await client.get("/api/teams/team_lead"), 403, "forbidden")


async def test_unknown_team_looks_the_same_as_a_forbidden_one_for_non_admins(client):
    await login(client, "u6")
    assert_error(await client.get("/api/teams/team_nope"), 403, "forbidden")


async def test_admin_opens_a_team_they_are_not_seeded_into(client):
    await login(client, "u1")
    response = await client.get("/api/teams/team_ops")
    assert response.status_code == 200
    # admins can own items in every team
    assert [m["id"] for m in response.json()["owner_candidates"]] == ["u1", "u4", "u8", "u9"]


async def test_admin_gets_404_for_a_missing_team(client):
    await login(client, "u1")
    assert_error(await client.get("/api/teams/team_nope"), 404, "not_found")


async def test_team_routes_require_a_session(client):
    assert_error(await client.get("/api/teams/team_lead"), 401, "unauthenticated")


async def test_observer_reads_but_cannot_write(app, client):
    async def write_probe() -> dict:
        return {"ok": True}

    app.router.add_api_route(
        "/api/teams/{team_id}/write-probe",
        write_probe,
        methods=["POST"],
        dependencies=[Depends(team_writer)],
    )
    await login(client, "u5")  # observer in Leadership
    reader = (await client.get("/api/teams/team_lead")).json()
    assert reader["viewer"]["can_write"] is False
    assert_error(await client.post("/api/teams/team_lead/write-probe"), 403, "forbidden")

    await login(client, "u2")
    assert (await client.post("/api/teams/team_lead/write-probe")).status_code == 200


# ------------------------------------------------------------------ session expiry


def _token_signed_at(offset_seconds: int, monkeypatch) -> str:
    """A session token whose signing time is `offset_seconds` from the real now."""
    import time

    from itsdangerous import TimestampSigner

    from app.auth import issue_session

    with monkeypatch.context() as patch:
        patch.setattr(TimestampSigner, "get_timestamp", lambda _: int(time.time()) + offset_seconds)
        return issue_session("u2", "a-test-secret-of-16+chars")


def test_a_token_signed_slightly_in_the_future_is_accepted(monkeypatch):
    # The clock stepped back a second after sign-in (WSL, VMs): the user must stay signed in.
    from app.auth import read_session

    assert read_session(_token_signed_at(+2, monkeypatch), "a-test-secret-of-16+chars") == "u2"


def test_a_token_older_than_seven_days_is_rejected(monkeypatch):
    from app.auth import SESSION_MAX_AGE_SECONDS, read_session

    old = _token_signed_at(-(SESSION_MAX_AGE_SECONDS + 60), monkeypatch)
    assert read_session(old, "a-test-secret-of-16+chars") is None
    fresh = _token_signed_at(-(SESSION_MAX_AGE_SECONDS - 60), monkeypatch)
    assert read_session(fresh, "a-test-secret-of-16+chars") == "u2"
