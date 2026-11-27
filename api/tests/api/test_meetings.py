"""Level 10 meetings over HTTP: start, join, advance, rate, end, and the frozen summary."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.clock import FixedClock
from app.models import Meeting
from tests.helpers import assert_error

TEAM = "/api/teams/team_lead"


async def start_as(client, team: str = "team_lead") -> dict:
    response = await client.post(f"/api/teams/{team}/meetings")
    assert response.status_code == 201, response.text
    return response.json()


async def active_count(session: AsyncSession, team_id: str) -> int:
    result = await session.scalars(
        select(Meeting.id).where(Meeting.team_id == team_id, Meeting.ended_at.is_(None))
    )
    return len(result.all())


# ------------------------------------------------------------------- start and read


async def test_start_creates_the_meeting_with_the_caller_as_facilitator(client_as):
    u2 = await client_as("u2")
    response = await u2.post(f"{TEAM}/meetings")
    assert response.status_code == 201, response.text
    state = response.json()
    assert state["status"] == "active"
    assert state["facilitator"] == {"id": "u2", "name": "Blake Brooks"}
    assert state["section"] == "scorecard"
    assert [a["id"] for a in state["attendees"]] == ["u2"]
    assert state["scorecard_week"] == "2026-11-02"
    assert [item["planned_seconds"] for item in state["agenda"]] == [300, 3600, 600]
    assert state["started_at"] == "2026-11-11T15:00:00Z"
    assert state["server_now"] == "2026-11-11T15:00:00Z"
    assert state["section_elapsed_seconds"] == 0
    assert state["section_over_time"] is False
    assert state["ratings"] == []
    assert state["average_rating"] is None

    active = (await u2.get(f"{TEAM}/meetings/active")).json()
    assert active["id"] == state["id"]
    sales = await u2.get("/api/teams/team_sales/meetings/active")
    assert sales.status_code == 200
    assert sales.json() is None


async def test_second_start_is_a_conflict_that_names_the_running_meeting(client_as):
    u2, u3 = await client_as("u2"), await client_as("u3")
    meeting = await start_as(u2)
    response = await u3.post(f"{TEAM}/meetings")
    assert_error(response, 409, "conflict")
    assert response.json()["error"]["details"] == {"meeting_id": meeting["id"]}


async def test_observer_and_outsider_cannot_start(client_as):
    assert_error(await (await client_as("u5")).post(f"{TEAM}/meetings"), 403, "forbidden")
    assert_error(await (await client_as("u6")).post(f"{TEAM}/meetings"), 403, "forbidden")


async def test_concurrent_starts_produce_exactly_one_meeting(client_as, session):
    clients = [await client_as(uid) for uid in ("u1", "u2", "u3", "u4")]
    responses = await asyncio.gather(*(c.post(f"{TEAM}/meetings") for c in clients))
    assert sorted(r.status_code for r in responses) == [201, 409, 409, 409]
    assert await active_count(session, "team_lead") == 1


# ----------------------------------------------------------------------------- join


async def test_join_adds_attendees_once_and_keeps_the_first_joined_at(client_as):
    u2, u3, u5, u6 = [await client_as(uid) for uid in ("u2", "u3", "u5", "u6")]
    meeting = await start_as(u2)
    url = f"{TEAM}/meetings/{meeting['id']}/join"

    first = (await u3.post(url)).json()
    assert [a["id"] for a in first["attendees"]] == ["u2", "u3"]
    joined_at = first["attendees"][1]["joined_at"]

    again = (await u3.post(url)).json()
    assert [a["id"] for a in again["attendees"]] == ["u2", "u3"]
    assert again["attendees"][1]["joined_at"] == joined_at

    observer = await u5.post(url)
    assert observer.status_code == 200
    assert "u5" in [a["id"] for a in observer.json()["attendees"]]

    assert_error(await u6.post(url), 403, "forbidden")


# -------------------------------------------------------------------------- timer


async def test_timer_goes_over_time_without_moving_the_section(client_as, clock: FixedClock):
    u2 = await client_as("u2")
    await start_as(u2)
    clock.advance(minutes=6)
    state = (await u2.get(f"{TEAM}/meetings/active")).json()
    assert state["section_elapsed_seconds"] == 360
    assert state["section_over_time"] is True
    assert state["section"] == "scorecard"


# ------------------------------------------------------------------------ advance


async def test_only_the_facilitator_advances_and_double_clicks_are_caught(client_as, clock):
    u2, u3 = await client_as("u2"), await client_as("u3")
    meeting = await start_as(u2)
    url = f"{TEAM}/meetings/{meeting['id']}/advance"

    assert_error(await u3.post(url), 403, "forbidden")

    clock.advance(minutes=2)
    ids = (await u2.post(url)).json()
    assert ids["section"] == "ids"
    assert ids["section_started_at"] == "2026-11-11T15:02:00Z"
    assert ids["section_elapsed_seconds"] == 0

    # A second click that still says "from scorecard" finds the meeting already moved on.
    assert_error(await u2.post(url, json={"from_section": "scorecard"}), 409, "conflict")

    conclude = (await u2.post(url)).json()
    assert conclude["section"] == "conclude"
    assert_error(await u2.post(url), 409, "conflict")


# ------------------------------------------------------------------------- rating


async def test_ratings_are_open_only_in_conclude_and_only_for_attendees(client_as):
    u2, u3, u4, u5 = [await client_as(uid) for uid in ("u2", "u3", "u4", "u5")]
    meeting = await start_as(u2)
    base = f"{TEAM}/meetings/{meeting['id']}"
    await u3.post(f"{base}/join")
    await u5.post(f"{base}/join")

    assert_error(await u2.put(f"{base}/rating", json={"rating": 8}), 409, "conflict")

    await u2.post(f"{base}/advance")
    await u2.post(f"{base}/advance")

    state = (await u2.put(f"{base}/rating", json={"rating": 8})).json()
    assert state["average_rating"] == 8.0
    state = (await u3.put(f"{base}/rating", json={"rating": 9})).json()
    assert state["average_rating"] == 8.5
    state = (await u3.put(f"{base}/rating", json={"rating": 7})).json()
    assert state["average_rating"] == 7.5
    assert [(r["user"]["id"], r["rating"]) for r in state["ratings"]] == [("u2", 8), ("u3", 7)]

    assert_error(await u5.put(f"{base}/rating", json={"rating": 5}), 403, "forbidden")
    assert_error(await u4.put(f"{base}/rating", json={"rating": 5}), 403, "forbidden")

    for bad in (0, 11, "8", 8.5):
        response = await u2.put(f"{base}/rating", json={"rating": bad})
        assert response.status_code == 422, (bad, response.text)


# ---------------------------------------------------------------------------- end


async def test_end_stops_the_meeting_and_nothing_changes_it_afterwards(client_as):
    u2, u3 = await client_as("u2"), await client_as("u3")
    meeting = await start_as(u2)
    base = f"{TEAM}/meetings/{meeting['id']}"

    assert_error(await u3.post(f"{base}/end"), 403, "forbidden")

    ended = await u2.post(f"{base}/end")
    assert ended.status_code == 200, ended.text
    assert ended.json()["status"] == "ended"
    assert ended.json()["ended_at"] == "2026-11-11T15:00:00Z"

    assert_error(await u2.post(f"{base}/advance"), 409, "conflict")
    assert_error(await u2.put(f"{base}/rating", json={"rating": 5}), 409, "conflict")
    assert_error(await u3.post(f"{base}/join"), 409, "conflict")
    assert_error(await u2.post(f"{base}/end"), 409, "conflict")

    assert (await u2.get(f"{TEAM}/meetings/active")).json() is None
    assert (await start_as(u2))["status"] == "active"


async def test_an_admin_can_end_a_meeting_someone_else_facilitates(client_as):
    # Otherwise a facilitator who walks away leaves the team unable to meet again.
    u2, u1 = await client_as("u2"), await client_as("u1")
    meeting = await start_as(u2)
    base = f"{TEAM}/meetings/{meeting['id']}"

    assert_error(await u1.post(f"{base}/advance"), 403, "forbidden")
    ended = await u1.post(f"{base}/end")

    assert ended.status_code == 200, ended.text
    assert ended.json()["status"] == "ended"
    assert ended.json()["facilitator"]["id"] == "u2"
    assert (await start_as(u2))["status"] == "active"


# ------------------------------------------------------------------------ summary


async def test_summary_of_a_meeting_is_frozen_when_it_ends(client_as, session, clock):
    u2, u3 = await client_as("u2"), await client_as("u3")
    meeting = await start_as(u2)
    mid = meeting["id"]
    base = f"{TEAM}/meetings/{mid}"
    await u3.post(f"{base}/join")

    await session.execute(
        text(
            "UPDATE issues SET solved_at = '2026-11-11T15:20:00Z', "
            "resolution_note = 'Rota agreed' WHERE id = 'i3'"
        )
    )
    new_todo = (
        await session.execute(
            text(
                "INSERT INTO todos (team_id, title, owner_id, due_date, created_at) "
                "VALUES ('team_lead', 'Publish the rota', 'u4', '2026-11-18', "
                "'2026-11-11T15:25:00Z') RETURNING id"
            )
        )
    ).scalar_one()
    await session.commit()

    clock.set(datetime(2026, 11, 11, 16, 0, tzinfo=UTC))
    await u2.post(f"{base}/advance")
    await u2.post(f"{base}/advance")
    await u2.put(f"{base}/rating", json={"rating": 8})
    await u3.put(f"{base}/rating", json={"rating": 9})
    clock.set(datetime(2026, 11, 11, 16, 10, tzinfo=UTC))
    assert (await u2.post(f"{base}/end")).status_code == 200

    summary = (await u2.get(f"{base}/summary")).json()
    assert summary["meeting_id"] == mid
    assert summary["scorecard_week"] == "2026-11-02"
    statuses = {m["id"]: m["status"] for m in summary["measurables"]}
    assert statuses == {
        "m1": "off_track",
        "m2": "on_track",
        "m3": "off_track",
        "m4": "on_track",
        "m5": "off_track",
    }
    assert [i["id"] for i in summary["issues_solved"]] == ["i3"]
    assert summary["issues_solved"][0]["resolution_note"] == "Rota agreed"
    assert [t["id"] for t in summary["todos_created"]] == [new_todo]
    assert [a["id"] for a in summary["attendees"]] == ["u2", "u3"]
    assert summary["rating"] == 8.5

    # Editing the score afterwards must not change what the ended meeting recorded.
    await session.execute(
        text(
            "UPDATE scores SET value = 20 WHERE measurable_id = 'm1' AND week_start = '2026-11-02'"
        )
    )
    await session.commit()
    again = (await u2.get(f"{base}/summary")).json()
    assert {m["id"]: m["status"] for m in again["measurables"]}["m1"] == "off_track"


async def test_seeded_summaries_are_served_as_stored(client_as):
    u2 = await client_as("u2")
    mt1 = (await u2.get(f"{TEAM}/meetings/mt1/summary")).json()
    assert mt1["scorecard_week"] == "2026-10-19"
    assert [i["id"] for i in mt1["issues_solved"]] == ["i7"]
    assert [t["id"] for t in mt1["todos_created"]] == ["t20"]
    assert [a["id"] for a in mt1["attendees"]] == ["u1", "u2", "u3", "u4", "u5"]
    assert mt1["rating"] == 8.0

    mt2 = (await u2.get(f"{TEAM}/meetings/mt2/summary")).json()
    assert mt2["scorecard_week"] == "2026-10-26"
    assert [i["id"] for i in mt2["issues_solved"]] == ["i6"]
    assert [t["id"] for t in mt2["todos_created"]] == ["t30"]
    assert mt2["rating"] == 8.3


async def test_summary_of_a_running_meeting_is_a_conflict(client_as):
    u2 = await client_as("u2")
    meeting = await start_as(u2)
    assert_error(await u2.get(f"{TEAM}/meetings/{meeting['id']}/summary"), 409, "conflict")


async def test_a_meeting_from_another_team_is_not_found(client_as):
    u2 = await client_as("u2")
    sales = await start_as(u2, team="team_sales")
    assert_error(await u2.get(f"{TEAM}/meetings/{sales['id']}"), 404, "not_found")
