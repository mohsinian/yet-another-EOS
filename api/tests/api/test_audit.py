"""Audit trail: every change records exactly one event, refused ones record nothing (spec 7b).

Changes are driven through the API as u2 (Blake Brooks, team member); an admin reads the
trail as u1 (Avery Admin). All events land in the team the change was made in.
"""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
from sqlalchemy import text

from tests.helpers import assert_error

TEAM = "/api/teams/team_lead"
AT = "2026-11-11T15:00:00Z"  # the fixed test clock
BLAKE = {"id": "u2", "name": "Blake Brooks"}


async def audit_page(client: httpx.AsyncClient, team: str = "team_lead", query: str = "") -> dict:
    response = await client.get(f"/api/teams/{team}/audit{query}")
    assert response.status_code == 200, response.text
    return response.json()


async def single_event(client: httpx.AsyncClient, team: str = "team_lead") -> dict[str, Any]:
    """The only event recorded so far in this team (each test starts from a clean seed)."""
    page = await audit_page(client, team)
    assert len(page["events"]) == 1, page
    assert page["next_before"] is None
    return page["events"][0]


async def test_score_set_and_cleared_record_the_previous_value(client_as):
    client = await client_as("u2")
    admin = await client_as("u1")
    url = f"{TEAM}/measurables/m1/scores/2026-11-09"

    created = await client.put(url, json={"value": 8.0})
    assert created.status_code == 200, created.text
    event = await single_event(admin)
    assert event["at"] == AT  # the app clock, never the database's
    assert event["actor"] == BLAKE
    assert event["action"] == "score.set"
    assert event["target_type"] == "score"
    assert event["target_id"] == "m1:2026-11-09"
    assert event["details"] == {
        "measurable_id": "m1",
        "measurable_name": "New deals closed",
        "week_start": "2026-11-09",
        "value": "8",  # plain form: 8.0 must not become "8.0" or "8.0000"
        "previous": None,
    }
    assert event["summary"] == "set New deals closed, week of Nov 9 to 8 (was empty)"

    await client.put(url, json={"value": 9})
    events = (await audit_page(admin))["events"]
    assert len(events) == 2
    assert events[0]["details"] == {
        "measurable_id": "m1",
        "measurable_name": "New deals closed",
        "week_start": "2026-11-09",
        "value": "9",
        "previous": "8",
    }
    assert events[0]["summary"] == "set New deals closed, week of Nov 9 to 9 (was 8)"

    # Decimals keep their plain form: 3.4 never "3.4000" (or "3.4000000000000004").
    await client.put(f"{TEAM}/measurables/m2/scores/2026-11-09", json={"value": 3.4})
    third = (await audit_page(admin))["events"][0]
    assert third["target_id"] == "m2:2026-11-09"
    assert third["details"]["value"] == "3.4"
    assert third["summary"] == "set Customer churn, week of Nov 9 to 3.4 (was empty)"

    cleared = await client.put(url, json={"value": None})
    assert cleared.status_code == 200, cleared.text
    event = (await audit_page(admin))["events"][0]
    assert event["action"] == "score.cleared"
    assert event["details"] == {
        "measurable_id": "m1",
        "measurable_name": "New deals closed",
        "week_start": "2026-11-09",
        "previous": "9",
    }
    assert event["summary"] == "cleared New deals closed, week of Nov 9 (was 9)"

    # Clearing an empty cell again changes nothing: still exactly four events.
    await client.put(url, json={"value": None})
    assert len((await audit_page(admin))["events"]) == 4


async def test_score_set_with_if_match_records_the_real_previous_value(client_as):
    client = await client_as("u2")
    admin = await client_as("u1")
    url = f"{TEAM}/measurables/m1/scores/2026-10-26"  # seeded: 9, version 1

    changed = await client.put(url, json={"value": 10}, headers={"If-Match": "1"})
    assert changed.status_code == 200, changed.text
    event = await single_event(admin)
    assert event["details"]["previous"] == "9"
    assert event["details"]["value"] == "10"

    # Entering a score where the client saw none (If-Match: 0).
    created = await client.put(
        f"{TEAM}/measurables/m5/scores/2026-10-19", json={"value": 510}, headers={"If-Match": "0"}
    )
    assert created.status_code == 200, created.text
    event = (await audit_page(admin))["events"][0]
    assert event["target_id"] == "m5:2026-10-19"
    assert event["details"]["previous"] is None


async def test_plain_issue_created_event(client_as):
    client = await client_as("u2")
    response = await client.post(
        f"{TEAM}/issues", json={"title": "Pricing page is confusing", "priority": 3}
    )
    assert response.status_code == 201, response.text
    event = await single_event(await client_as("u1"))
    assert event["action"] == "issue.created"
    assert event["target_type"] == "issue"
    assert event["target_id"] == response.json()["id"]
    assert event["details"] == {
        "title": "Pricing page is confusing",
        "priority": 3,
        "source": None,
    }
    assert event["summary"] == 'created the Issue "Pricing page is confusing"'


async def test_make_it_an_issue_records_one_event_per_created_issue(client_as):
    client = await client_as("u2")
    admin = await client_as("u1")

    scorecard = await client.post(f"{TEAM}/measurables/m5/scores/2026-10-19/issue")
    assert scorecard.status_code == 201, scorecard.text
    event = await single_event(admin)
    assert event["target_id"] == scorecard.json()["id"]
    assert event["details"] == {
        "title": "Cash on hand, week of Oct 19",
        "priority": None,
        "source": {
            "kind": "scorecard",
            "measurable_id": "m5",
            "measurable_name": "Cash on hand",
            "week_start": "2026-10-19",
        },
    }
    assert event["summary"] == 'created the Issue "Cash on hand, week of Oct 19" from the Scorecard'

    # The second click returns the existing Issue (200): no new event.
    again = await client.post(f"{TEAM}/measurables/m5/scores/2026-10-19/issue")
    assert again.status_code == 200
    assert len((await audit_page(admin))["events"]) == 1

    rock = await client.post(f"{TEAM}/rocks/r4/issue")  # r4 "Refresh brand" is off track
    assert rock.status_code == 201, rock.text
    event = (await audit_page(admin))["events"][0]
    assert event["details"]["source"] == {
        "kind": "rock",
        "rock_id": "r4",
        "rock_title": "Refresh brand",
    }
    assert event["summary"] == 'created the Issue "Refresh brand, off track" from a Rock'

    todo = await client.post(f"{TEAM}/todos/t12/issue")  # t12 is overdue
    assert todo.status_code == 201, todo.text
    event = (await audit_page(admin))["events"][0]
    assert event["details"]["source"] == {
        "kind": "todo",
        "todo_id": "t12",
        "todo_title": "Publish hiring ad",
    }
    assert event["summary"] == 'created the Issue "Publish hiring ad, overdue" from a To-Do'

    # An on-track Rock is refused (422): nothing recorded.
    assert_error(await client.post(f"{TEAM}/rocks/r1/issue"), 422, "validation_error")
    # So is an on-track Scorecard cell (m4 hit its exact goal).
    assert_error(
        await client.post(f"{TEAM}/measurables/m4/scores/2026-11-02/issue"), 422, "validation_error"
    )
    assert len((await audit_page(admin))["events"]) == 3


async def test_priority_and_solve_events(client_as):
    client = await client_as("u2")
    admin = await client_as("u1")
    url = f"{TEAM}/issues/i4"

    await client.patch(url, json={"priority": 2})
    event = await single_event(admin)
    assert event["action"] == "issue.priority_set"
    assert event["target_id"] == "i4"
    assert event["details"] == {
        "title": "Idea: quarterly customer survey",
        "from": None,
        "to": 2,
    }
    assert (
        event["summary"] == 'set the priority of "Idea: quarterly customer survey" to 2 (was none)'
    )

    # The same priority again: no event.
    await client.patch(url, json={"priority": 2})
    assert len((await audit_page(admin))["events"]) == 1

    await client.patch(url, json={"priority": 4})
    event = (await audit_page(admin))["events"][0]
    assert event["summary"] == 'set the priority of "Idea: quarterly customer survey" to 4 (was 2)'

    await client.patch(url, json={"priority": None})
    event = (await audit_page(admin))["events"][0]
    assert event["summary"] == 'cleared the priority of "Idea: quarterly customer survey" (was 4)'
    assert len((await audit_page(admin))["events"]) == 3

    solved = await client.post(f"{TEAM}/issues/i3/solve", json={"resolution_note": "Rota updated"})
    assert solved.status_code == 200, solved.text
    event = (await audit_page(admin))["events"][0]
    assert event["action"] == "issue.solved"
    assert event["target_id"] == "i3"
    assert event["details"] == {
        "title": "Support coverage on weekends",
        "resolution_note": "Rota updated",
    }
    assert event["summary"] == 'solved "Support coverage on weekends"'


async def test_todo_created_done_and_reopened_events(client_as):
    client = await client_as("u2")
    admin = await client_as("u1")

    created = await client.post(
        f"{TEAM}/issues/i1/todos", json={"title": "Call the shortlist", "owner_id": "u3"}
    )
    assert created.status_code == 201, created.text
    event = await single_event(admin)
    assert event["action"] == "todo.created"
    assert event["target_type"] == "todo"
    assert event["target_id"] == created.json()["id"]
    assert event["details"] == {
        "title": "Call the shortlist",
        "owner_id": "u3",
        "owner_name": "Casey Cho",
        "due_date": "2026-11-18",  # seven days from the app clock, company time
        "source_issue_id": "i1",
    }
    assert event["summary"] == 'added the To-Do "Call the shortlist" for Casey Cho, due Nov 18'

    url = f"{TEAM}/todos/t31"  # "Send portal beta invites", open
    await client.patch(url, json={"done": True})
    event = (await audit_page(admin))["events"][0]
    assert event["action"] == "todo.done"
    assert event["details"] == {"title": "Send portal beta invites"}
    assert event["summary"] == 'marked "Send portal beta invites" done'

    await client.patch(url, json={"done": True})  # already done: no event
    assert len((await audit_page(admin))["events"]) == 2

    await client.patch(url, json={"done": False})
    event = (await audit_page(admin))["events"][0]
    assert event["action"] == "todo.reopened"
    assert event["summary"] == 'marked "Send portal beta invites" not done'


async def test_meeting_events(client_as):
    u2, u3 = await client_as("u2"), await client_as("u3")
    admin = await client_as("u1")

    started = await u2.post(f"{TEAM}/meetings")
    assert started.status_code == 201, started.text
    base = f"{TEAM}/meetings/{started.json()['id']}"
    event = await single_event(admin)
    assert event["action"] == "meeting.started"
    assert event["actor"] == BLAKE
    assert event["target_type"] == "meeting"
    assert event["target_id"] == started.json()["id"]
    assert event["details"] == {}
    assert event["summary"] == "started the meeting"

    joined = await u3.post(f"{base}/join")
    assert joined.status_code == 200, joined.text
    event = (await audit_page(admin))["events"][0]
    assert event["action"] == "meeting.joined"
    assert event["details"] == {}
    assert event["summary"] == "joined the meeting"

    # A second join is a no-op: no event.
    await u3.post(f"{base}/join")
    assert len((await audit_page(admin))["events"]) == 2

    await u2.post(f"{base}/advance")  # scorecard -> ids
    event = (await audit_page(admin))["events"][0]
    assert event["action"] == "meeting.advanced"
    assert event["details"] == {"from": "scorecard", "to": "ids"}
    assert event["summary"] == "moved the meeting to IDS"

    await u2.post(f"{base}/advance")  # ids -> conclude
    event = (await audit_page(admin))["events"][0]
    assert event["summary"] == "moved the meeting to Conclude"

    rated = await u3.put(f"{base}/rating", json={"rating": 8})
    assert rated.status_code == 200, rated.text
    event = (await audit_page(admin))["events"][0]
    assert event["action"] == "meeting.rated"
    assert event["details"] == {"rating": 8, "previous": None}
    assert event["summary"] == "rated the meeting 8"

    await u3.put(f"{base}/rating", json={"rating": 9})
    event = (await audit_page(admin))["events"][0]
    assert event["details"] == {"rating": 9, "previous": 8}
    assert event["summary"] == "rated the meeting 9 (was 8)"

    await u3.put(f"{base}/rating", json={"rating": 9})  # unchanged: no event
    assert len((await audit_page(admin))["events"]) == 6

    ended = await u2.post(f"{base}/end")  # the facilitator ends it, in Conclude
    assert ended.status_code == 200, ended.text
    event = (await audit_page(admin))["events"][0]
    assert event["action"] == "meeting.ended"
    assert event["details"] == {
        "section": "conclude",
        "facilitator_id": "u2",
        "facilitator_name": "Blake Brooks",
    }
    assert event["summary"] == "ended the meeting"
    assert len((await audit_page(admin))["events"]) == 7


async def test_only_the_facilitator_ends_and_an_early_end_names_the_section(client_as):
    u2, admin = await client_as("u2"), await client_as("u1")
    started = await u2.post(f"{TEAM}/meetings")
    base = f"{TEAM}/meetings/{started.json()['id']}"
    await u2.post(f"{base}/advance")  # now in IDS

    # The brief: only the facilitator ends it, admins included; a refused end records nothing.
    assert_error(await admin.post(f"{base}/end"), 403, "forbidden")
    actions = [e["action"] for e in (await audit_page(admin))["events"]]
    assert actions == ["meeting.advanced", "meeting.started"]

    ended = await u2.post(f"{base}/end")
    assert ended.status_code == 200, ended.text
    page = await audit_page(admin)
    assert [e["action"] for e in page["events"]] == [
        "meeting.ended",
        "meeting.advanced",
        "meeting.started",
    ]
    assert page["next_before"] is None
    event = page["events"][0]
    assert event["action"] == "meeting.ended"
    assert event["actor"] == BLAKE
    assert event["details"] == {
        "section": "ids",
        "facilitator_id": "u2",
        "facilitator_name": "Blake Brooks",
    }
    assert event["summary"] == "ended the meeting early, in IDS"


async def test_refused_and_unchanged_writes_record_nothing(client_as):
    client = await client_as("u2")
    observer = await client_as("u5")
    admin = await client_as("u1")
    url = f"{TEAM}/measurables/m1/scores/2026-11-09"

    await client.put(url, json={"value": 12})
    assert len((await audit_page(admin))["events"]) == 1

    # A stale If-Match (412).
    stale = await client.put(
        f"{TEAM}/measurables/m1/scores/2026-10-26", json={"value": 10}, headers={"If-Match": "7"}
    )
    assert_error(stale, 412, "precondition_failed")
    assert len((await audit_page(admin))["events"]) == 1

    # An Observer's write (403).
    assert_error(await observer.put(url, json={"value": 1}), 403, "forbidden")
    assert len((await audit_page(admin))["events"]) == 1

    # An unchanged score (200, nothing changed).
    await client.put(url, json={"value": 12})
    assert len((await audit_page(admin))["events"]) == 1

    # An unchanged priority (i1 is already at 5).
    await client.patch(f"{TEAM}/issues/i1", json={"priority": 5})
    assert len((await audit_page(admin))["events"]) == 1

    # A join by someone already in the meeting (the start made its caller an attendee).
    started = await u2_start(client)
    assert len((await audit_page(admin))["events"]) == 2  # the start itself is an event
    await client.post(f"{TEAM}/meetings/{started['id']}/join")
    assert len((await audit_page(admin))["events"]) == 2


async def u2_start(client: httpx.AsyncClient) -> dict:
    response = await client.post(f"{TEAM}/meetings")
    assert response.status_code == 201, response.text
    return response.json()


async def test_only_admins_can_read_the_activity_log(client_as):
    u1, u2, u5 = await client_as("u1"), await client_as("u2"), await client_as("u5")
    assert (await u1.get(f"{TEAM}/audit")).status_code == 200
    response = await u2.get(f"{TEAM}/audit")
    assert_error(response, 403, "forbidden")
    assert_error(await u5.get(f"{TEAM}/audit"), 403, "forbidden")
    anonymous = await client_as(None)
    assert_error(await anonymous.get(f"{TEAM}/audit"), 401, "unauthenticated")


async def test_an_admin_reads_one_teams_events_at_a_time(client_as):
    client = await client_as("u2")  # Blake is a member of team_lead and team_sales
    await client.put(f"{TEAM}/measurables/m1/scores/2026-11-09", json={"value": 12})
    await client.put("/api/teams/team_sales/measurables/m6/scores/2026-11-09", json={"value": 40})

    admin = await client_as("u1")
    lead = await audit_page(admin, "team_lead")
    sales = await audit_page(admin, "team_sales")
    assert [e["target_id"] for e in lead["events"]] == ["m1:2026-11-09"]
    assert [e["target_id"] for e in sales["events"]] == ["m6:2026-11-09"]
    assert lead["next_before"] is None and sales["next_before"] is None


async def test_paging_walks_newest_first_to_the_oldest_event(client_as):
    client = await client_as("u2")
    # Six events: five priority changes on i4 (none -> 1 -> ... -> 5), then a score.
    for priority in (1, 2, 3, 4, 5):
        await client.patch(f"{TEAM}/issues/i4", json={"priority": priority})
    await client.put(f"{TEAM}/measurables/m1/scores/2026-11-09", json={"value": 12})

    admin = await client_as("u1")
    seen: list[dict] = []
    before: int | None = None
    while True:
        query = "?limit=2" + ("" if before is None else f"&before={before}")
        page = await audit_page(admin, query=query)
        ids = [event["id"] for event in page["events"]]
        assert len(ids) <= 2
        assert ids == sorted(ids, reverse=True)
        seen.extend(page["events"])
        if page["next_before"] is None:
            break
        assert page["next_before"] == ids[-1]
        before = page["next_before"]

    assert len(seen) == 6
    assert len({event["id"] for event in seen}) == 6  # no duplicates
    ids = [event["id"] for event in seen]
    assert ids == list(range(ids[0], ids[0] - len(ids), -1))  # newest first, no gaps
    # Newest first: the score, then the priority changes 5..1.
    assert [event["action"] for event in seen] == ["score.set"] + ["issue.priority_set"] * 5
    assert [event["details"]["to"] for event in seen[1:]] == [5, 4, 3, 2, 1]


async def test_limit_and_before_are_validated(client_as):
    admin = await client_as("u1")
    assert_error(await admin.get(f"{TEAM}/audit?limit=0"), 422, "validation_error")
    assert_error(await admin.get(f"{TEAM}/audit?limit=201"), 422, "validation_error")
    assert (await admin.get(f"{TEAM}/audit?limit=200")).status_code == 200


# ------------------------------------------------------------- simultaneous changes


async def test_two_simultaneous_done_clicks_record_one_event_and_keep_one_done_time(client_as):
    # The To-Do row is locked, so the second click sees the first one's result.
    blake, casey, admin = await client_as("u2"), await client_as("u3"), await client_as("u1")
    url = f"{TEAM}/todos/t12"
    responses = await asyncio.gather(
        blake.patch(url, json={"done": True}), casey.patch(url, json={"done": True})
    )
    assert [r.status_code for r in responses] == [200, 200]
    assert len({r.json()["done_at"] for r in responses}) == 1
    events = (await audit_page(admin))["events"]
    assert [e["action"] for e in events] == ["todo.done"]


async def test_simultaneous_saves_of_one_cell_each_name_the_value_they_replaced(client_as):
    # m1, week of Nov 2 holds 8 in the seed. Two saves at once run one after the other, so
    # one replaced 8 and the other replaced the first one's value.
    blake, casey, admin = await client_as("u2"), await client_as("u3"), await client_as("u1")
    url = f"{TEAM}/measurables/m1/scores/2026-11-02"
    responses = await asyncio.gather(
        blake.put(url, json={"value": 10}), casey.put(url, json={"value": 11})
    )
    assert [r.status_code for r in responses] == [200, 200]
    events = (await audit_page(admin))["events"]
    assert [e["action"] for e in events] == ["score.set", "score.set"]
    older, newer = events[1]["details"], events[0]["details"]
    assert older["previous"] == "8"
    assert newer["previous"] == older["value"]


async def test_simultaneous_clears_of_one_cell_record_one_event(client_as):
    blake, casey, admin = await client_as("u2"), await client_as("u3"), await client_as("u1")
    url = f"{TEAM}/measurables/m1/scores/2026-11-02"
    responses = await asyncio.gather(
        blake.put(url, json={"value": None}), casey.put(url, json={"value": None})
    )
    assert [r.status_code for r in responses] == [200, 200]
    events = (await audit_page(admin))["events"]
    assert [e["action"] for e in events] == ["score.cleared"]
    assert events[0]["details"]["previous"] == "8"


async def test_a_stored_event_of_an_unexpected_shape_does_not_break_the_page(client_as, session):
    await session.execute(
        text(
            "INSERT INTO audit_events (team_id, actor_id, at, action, target_type, target_id,"
            " details) VALUES ('team_lead', 'u2', '2026-11-11T15:00:00Z', 'meeting.advanced',"
            " 'meeting', 'mt9', '{\"to\": \"retro\"}')"
        )
    )
    await session.commit()
    event = await single_event(await client_as("u1"))
    assert event["summary"] == "meeting.advanced"
