"""`describe` turns a stored audit event into the sentence after the actor's name (spec 7b).

Pure: no database, only the snapshots the events store.
"""

from app.services.audit import describe, summary_of


def score_details(**overrides):
    details = {
        "measurable_id": "m1",
        "measurable_name": "New deals closed",
        "week_start": "2026-11-02",
        "value": "8",
        "previous": "7",
    }
    details.update(overrides)
    return details


def test_score_set_names_the_week_and_the_previous_value():
    assert (
        describe("score.set", score_details()) == "set New deals closed, week of Nov 2 to 8 (was 7)"
    )
    assert describe("score.set", score_details(value="3.4", previous="3")) == (
        "set New deals closed, week of Nov 2 to 3.4 (was 3)"
    )


def test_score_set_with_no_previous_score_says_it_was_empty():
    details = score_details(value="8", previous=None)
    assert describe("score.set", details) == "set New deals closed, week of Nov 2 to 8 (was empty)"


def test_score_cleared():
    details = score_details(previous="7")
    del details["value"]
    assert describe("score.cleared", details) == "cleared New deals closed, week of Nov 2 (was 7)"


def test_issue_created_with_and_without_a_source():
    plain = {"title": "Hiring pipeline is slow", "priority": None, "source": None}
    assert describe("issue.created", plain) == 'created the Issue "Hiring pipeline is slow"'
    scorecard = {
        "title": "New deals closed, week of Nov 2",
        "priority": None,
        "source": {
            "kind": "scorecard",
            "measurable_id": "m1",
            "measurable_name": "New deals closed",
            "week_start": "2026-11-02",
        },
    }
    assert describe("issue.created", scorecard) == (
        'created the Issue "New deals closed, week of Nov 2" from the Scorecard'
    )
    rock = {
        "title": "Refresh brand, off track",
        "priority": None,
        "source": {"kind": "rock", "rock_id": "r4", "rock_title": "Refresh brand"},
    }
    assert (
        describe("issue.created", rock)
        == 'created the Issue "Refresh brand, off track" from a Rock'
    )
    todo = {
        "title": "Publish hiring ad, overdue",
        "priority": None,
        "source": {"kind": "todo", "todo_id": "t12", "todo_title": "Publish hiring ad"},
    }
    assert describe("issue.created", todo) == (
        'created the Issue "Publish hiring ad, overdue" from a To-Do'
    )


def test_priority_set_from_a_number_from_none_and_cleared():
    title = "Idea: quarterly customer survey"
    assert describe("issue.priority_set", {"title": title, "from": 4, "to": 2}) == (
        f'set the priority of "{title}" to 2 (was 4)'
    )
    assert describe("issue.priority_set", {"title": title, "from": None, "to": 2}) == (
        f'set the priority of "{title}" to 2 (was none)'
    )
    assert describe("issue.priority_set", {"title": title, "from": 4, "to": None}) == (
        f'cleared the priority of "{title}" (was 4)'
    )


def test_issue_solved():
    details = {"title": "Two key accounts at risk", "resolution_note": "Called both."}
    assert describe("issue.solved", details) == 'solved "Two key accounts at risk"'


def test_todo_created_names_the_owner_and_the_due_date():
    details = {
        "title": "Call the shortlist",
        "owner_id": "u3",
        "owner_name": "Casey Cho",
        "due_date": "2026-11-18",
        "source_issue_id": "i1",
    }
    assert (
        describe("todo.created", details)
        == 'added the To-Do "Call the shortlist" for Casey Cho, due Nov 18'
    )


def test_todo_done_and_reopened():
    details = {"title": "Send portal beta invites"}
    assert describe("todo.done", details) == 'marked "Send portal beta invites" done'
    assert describe("todo.reopened", details) == 'marked "Send portal beta invites" not done'


def test_meeting_started_joined_and_advanced():
    assert describe("meeting.started", {}) == "started the meeting"
    assert describe("meeting.joined", {}) == "joined the meeting"
    assert (
        describe("meeting.advanced", {"from": "scorecard", "to": "ids"})
        == "moved the meeting to IDS"
    )
    assert describe("meeting.advanced", {"from": "ids", "to": "conclude"}) == (
        "moved the meeting to Conclude"
    )


def test_meeting_rated_with_and_without_a_previous_rating():
    assert describe("meeting.rated", {"rating": 9, "previous": None}) == "rated the meeting 9"
    assert describe("meeting.rated", {"rating": 9, "previous": 8}) == "rated the meeting 9 (was 8)"


def test_meeting_ended_in_conclude_by_its_facilitator():
    details = {"section": "conclude", "facilitator_id": "u2", "facilitator_name": "Blake Brooks"}
    assert describe("meeting.ended", details, actor_id="u2") == "ended the meeting"


def test_meeting_ended_early_names_the_section():
    ids = {"section": "ids", "facilitator_id": "u2", "facilitator_name": "Blake Brooks"}
    assert describe("meeting.ended", ids, actor_id="u2") == "ended the meeting early, in IDS"


def test_an_older_row_ended_by_someone_else_names_the_facilitator():
    # Only rows from before Phase 8, when an admin could end someone else's meeting.
    ids = {"section": "ids", "facilitator_id": "u2", "facilitator_name": "Blake Brooks"}
    assert describe("meeting.ended", ids, actor_id="u1") == (
        "ended the meeting early, in IDS (Blake Brooks was facilitating)"
    )
    scorecard = {"section": "scorecard", "facilitator_id": "u2", "facilitator_name": "Blake Brooks"}
    assert describe("meeting.ended", scorecard, actor_id="u3") == (
        "ended the meeting early, in Scorecard (Blake Brooks was facilitating)"
    )


def test_summary_of_falls_back_to_the_action_for_an_unexpected_shape():
    assert summary_of("meeting.advanced", {"to": "retro"}) == "meeting.advanced"
    assert summary_of("score.set", {}) == "score.set"
    assert summary_of("issue.solved", {"title": "Hiring"}) == 'solved "Hiring"'
