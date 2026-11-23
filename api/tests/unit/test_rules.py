from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from app.domain.rules import (
    Goal,
    IssueFacts,
    MeasurableFacts,
    MilestoneFacts,
    TodoFacts,
    goal_met,
    in_window,
    is_overdue,
    measurable_status,
    meeting_rating,
    meeting_scorecard_week,
    meeting_summary,
    one_decimal_half_up,
    order_issues,
    percent_half_up,
    rock_progress,
    rock_status,
    todo_completion,
)

CHICAGO = ZoneInfo("America/Chicago")
D = Decimal


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text)


# ------------------------------------------------------------------------ rounding


@pytest.mark.parametrize(
    ("num", "den", "percent"),
    [
        (1, 8, 13),  # 12.5 -> 13 (half up, the brief's example)
        (2, 3, 67),
        (1, 3, 33),
        (9, 10, 90),
        (0, 5, 0),
        (5, 5, 100),
        (1, 200, 1),  # 0.5 -> 1
        (1, 201, 0),  # 0.4975 -> 0
    ],
)
def test_percent_half_up(num, den, percent):
    assert percent_half_up(num, den) == percent


@pytest.mark.parametrize(("value", "rounded"), [("8.25", "8.3"), ("8.35", "8.4"), ("8.24", "8.2")])
def test_one_decimal_half_up(value, rounded):
    assert one_decimal_half_up(D(value)) == D(rounded)


# --------------------------------------------------------------- measurable status


@pytest.mark.parametrize(
    ("goal", "score", "met"),
    [
        (Goal("at_least", value=D(10)), D(10), True),  # boundary is on track
        (Goal("at_least", value=D(10)), D("9.99"), False),
        (Goal("at_most", value=D("3.0")), D("3.0"), True),  # boundary
        (Goal("at_most", value=D("3.0")), D("3.1"), False),
        (Goal("between", min=D(2), max=D(4)), D(2), True),  # lower boundary
        (Goal("between", min=D(2), max=D(4)), D(4), True),  # upper boundary
        (Goal("between", min=D(2), max=D(4)), D("1.8"), False),
        (Goal("between", min=D(2), max=D(4)), D("4.1"), False),
        (Goal("exactly", value=D(1)), D("1.0"), True),
        (Goal("exactly", value=D(1)), D(2), False),
    ],
)
def test_goal_met(goal, score, met):
    assert goal_met(goal, score) is met


def test_closed_week_without_score_is_off_track():
    goal = Goal("at_least", value=D(500))
    assert (
        measurable_status(goal, None, date(2026, 11, 2), current_week=date(2026, 11, 9))
        == "off_track"
    )


def test_current_week_without_score_is_pending():
    goal = Goal("at_least", value=D(500))
    assert (
        measurable_status(goal, None, date(2026, 11, 9), current_week=date(2026, 11, 9))
        == "pending"
    )


def test_current_week_with_score_is_evaluated():
    goal = Goal("at_least", value=D(500))
    status = measurable_status(goal, D(520), date(2026, 11, 9), current_week=date(2026, 11, 9))
    assert status == "on_track"


# ---------------------------------------------------------------- To-Do completion


def todo(tid: str, due: str, done_at: str | None = None) -> TodoFacts:
    return TodoFacts(
        id=tid,
        due_date=date.fromisoformat(due),
        done_at=None if done_at is None else utc(done_at),
        created_at=utc("2026-10-01T15:00:00Z"),
    )


def test_no_todos_due_means_no_rate():
    assert todo_completion([todo("t1", "2026-11-16")], date(2026, 11, 2), CHICAGO) is None


def test_exactly_ninety_percent_meets_target():
    todos = [todo(f"t{n}", "2026-11-04", "2026-11-04T15:00:00Z") for n in range(9)]
    todos.append(todo("t9", "2026-11-04"))
    result = todo_completion(todos, date(2026, 11, 2), CHICAGO)
    assert (result.due, result.done, result.rate_percent, result.meets_target) == (10, 9, 90, True)


def test_target_uses_exact_ratio_not_rounded_percent():
    # 60/67 = 89.55% rounds to 90% but is below the 90% target
    todos = [todo(f"d{n}", "2026-11-04", "2026-11-04T15:00:00Z") for n in range(60)]
    todos += [todo(f"o{n}", "2026-11-04") for n in range(7)]
    result = todo_completion(todos, date(2026, 11, 2), CHICAGO)
    assert (result.rate_percent, result.meets_target) == (90, False)


def test_done_at_end_of_sunday_counts_but_monday_does_not():
    todos = [
        todo("t28", "2026-11-06", "2026-11-09T05:59:00Z"),  # Sun 23:59 CST
        todo("t29", "2026-11-08", "2026-11-09T06:01:00Z"),  # Mon 00:01 CST: after its due week
    ]
    result = todo_completion(todos, date(2026, 11, 2), CHICAGO)
    assert (result.due, result.done, result.rate_percent) == (2, 1, 50)


def test_week_end_follows_daylight_saving_change():
    # Week of Oct 26 ends at Nov 2 06:00Z (CST), not 05:00Z (CDT)
    result = todo_completion(
        [todo("t11", "2026-10-30", "2026-11-02T05:30:00Z")], date(2026, 10, 26), CHICAGO
    )
    assert (result.due, result.done) == (1, 1)


def test_done_early_counts_and_sunday_due_belongs_to_the_week():
    todos = [
        todo("a", "2026-11-08", "2026-10-30T15:00:00Z"),  # due Sunday, done the week before
        todo("b", "2026-11-09"),  # due the next Monday: not in this week
    ]
    result = todo_completion(todos, date(2026, 11, 2), CHICAGO)
    assert (result.due, result.done) == (1, 1)


def test_overdue_boundaries():
    today = date(2026, 11, 11)
    assert is_overdue(todo("t31", "2026-11-10"), today) is True
    assert is_overdue(todo("t30", "2026-11-11"), today) is False  # due today
    assert is_overdue(todo("t11", "2026-10-30", "2026-11-02T05:30:00Z"), today) is False  # done


# ------------------------------------------------------------------------- Rocks


def ms(mid: str, due: str, done: bool = False) -> MilestoneFacts:
    return MilestoneFacts(id=mid, due_date=date.fromisoformat(due), done=done)


TODAY = date(2026, 11, 11)


def test_complete_wins_over_past_due_milestone():
    assert rock_status("complete", [ms("a", "2026-11-01")], TODAY) == "complete"


def test_set_off_track_stays_off_track():
    assert rock_status("off_track", [], TODAY) == "off_track"


def test_unfinished_milestone_due_yesterday_makes_rock_off_track():
    assert rock_status("on_track", [ms("ms5", "2026-11-10")], TODAY) == "off_track"


def test_milestone_due_today_is_not_past_due():
    assert rock_status("on_track", [ms("ms2", "2026-11-11")], TODAY) == "on_track"


def test_done_milestone_in_the_past_is_fine():
    assert rock_status("on_track", [ms("ms1", "2026-10-15", done=True)], TODAY) == "on_track"


def test_no_milestones_uses_set_status():
    assert rock_status("on_track", [], TODAY) == "on_track"


@pytest.mark.parametrize(
    ("status", "milestones", "percent"),
    [
        ("on_track", [], 0),
        ("complete", [], 100),
        (
            "on_track",
            [ms("a", "2026-12-01", True)] + [ms(f"b{n}", "2026-12-01") for n in range(7)],
            13,
        ),
        (
            "on_track",
            [ms("a", "2026-12-01", True), ms("b", "2026-12-01"), ms("c", "2026-12-01")],
            33,
        ),
        ("complete", [ms("a", "2026-12-01", True), ms("b", "2026-12-01")], 50),
    ],
)
def test_rock_progress(status, milestones, percent):
    assert rock_progress(status, milestones) == percent


# ------------------------------------------------------------------------ Issues


def test_issue_order_priority_then_oldest_with_no_priority_last():
    issues = [
        IssueFacts("old-none", None, utc("2026-01-01T00:00:00Z"), None),
        IssueFacts("p5-new", 5, utc("2026-10-20T14:00:00Z"), None),
        IssueFacts("p3", 3, utc("2026-10-05T15:00:00Z"), None),
        IssueFacts("p5-old", 5, utc("2026-10-14T16:00:00Z"), None),
        IssueFacts("p1", 1, utc("2026-09-01T00:00:00Z"), None),
    ]
    assert [i.id for i in order_issues(issues)] == ["p5-old", "p5-new", "p3", "p1", "old-none"]


def test_issue_order_tie_breaks_on_id():
    same = utc("2026-11-11T15:00:00Z")
    issues = [IssueFacts("i12", 2, same, None), IssueFacts("i11", 2, same, None)]
    assert [i.id for i in order_issues(issues)] == ["i11", "i12"]


# ---------------------------------------------------------------------- Meetings


@pytest.mark.parametrize(
    ("ratings", "expected"),
    [
        ([], None),  # no ratings: no score
        ([8, 9, 7], D("8.0")),
        ([8, 9, 8, 8], D("8.3")),  # 8.25 rounds half up
        ([9, 9, 8], D("8.7")),
        ([1], D("1.0")),
    ],
)
def test_meeting_rating(ratings, expected):
    assert meeting_rating(ratings) == expected


def test_meeting_reviews_last_closed_week_at_start():
    assert meeting_scorecard_week(utc("2026-10-28T15:00:00Z"), CHICAGO) == date(2026, 10, 19)
    # Monday 00:30 local: the week that just closed is the one being reviewed
    assert meeting_scorecard_week(utc("2026-11-09T06:30:00Z"), CHICAGO) == date(2026, 11, 2)


def test_window_is_inclusive():
    start, end = utc("2026-11-04T15:00:00Z"), utc("2026-11-04T16:20:00Z")
    assert in_window(start, start, end) and in_window(end, start, end)
    assert not in_window(None, start, end)
    assert not in_window(utc("2026-11-04T16:20:01Z"), start, end)


def test_meeting_summary():
    start, end = utc("2026-11-04T15:00:00Z"), utc("2026-11-04T16:20:00Z")
    measurables = [
        MeasurableFacts("m1", Goal("at_least", value=D(10)), {date(2026, 10, 26): D(9)}),
        MeasurableFacts("m5", Goal("at_least", value=D(500)), {}),  # missing -> off track
    ]
    issues = [
        IssueFacts("i6", 2, utc("2026-11-03T14:00:00Z"), utc("2026-11-04T15:40:00Z")),
        IssueFacts("i7", 4, utc("2026-10-20T15:00:00Z"), utc("2026-10-28T15:30:00Z")),
    ]
    todos = [
        TodoFacts("t30", date(2026, 11, 11), None, utc("2026-11-04T15:45:00Z")),
        TodoFacts("t31", date(2026, 11, 10), None, utc("2026-11-03T21:00:00Z")),
    ]
    summary = meeting_summary(
        started_at=start,
        ended_at=end,
        tz=CHICAGO,
        measurables=measurables,
        issues=issues,
        todos=todos,
        attendee_ids=["u3", "u1", "u2"],
        ratings=[8, 9, 8, 8],
    )
    assert summary.scorecard_week == date(2026, 10, 26)
    assert summary.measurable_status == {"m1": "off_track", "m5": "off_track"}
    assert summary.issues_solved == ["i6"]
    assert summary.todos_created == ["t30"]
    assert summary.attendee_ids == ["u1", "u2", "u3"]
    assert summary.rating == D("8.3")
