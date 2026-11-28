"""Audit trail: how a change to a team's data becomes a readable event (spec 7b).

`record` adds one AuditEvent row to the caller's session: it never commits, so an event is
written in the same transaction as the change it describes, and a refused or rolled-back
request records nothing. Each event stores the names and titles it needs (a snapshot), so
describing it later needs no joins.

`describe` turns a recorded event into the sentence shown after the actor's name on the
Activity page, in company terms. It is a pure function of the stored action and details,
so the stored snapshot alone must carry everything the sentence says.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditEvent, User

# Section keys as the Activity page shows them (the meeting agenda's titles).
SECTION_TITLES = {"scorecard": "Scorecard", "ids": "IDS", "conclude": "Conclude"}


def decimal_text(value: Decimal) -> str:
    """A score as a plain string without trailing zeros: "8", "3.4", never "8.0000"."""
    return format(value.normalize(), "f")


def date_text(value: date) -> str:
    """A calendar date as the JSON-safe "YYYY-MM-DD" the snapshot stores."""
    return value.isoformat()


def optional_decimal(value: Decimal | None) -> str | None:
    """Like `decimal_text`, for values that may be absent (a previous score, a priority)."""
    return None if value is None else decimal_text(value)


async def record(
    session: AsyncSession,
    *,
    team_id: str,
    actor: User,
    at: datetime,
    action: str,
    target_type: str,
    target_id: str,
    details: dict[str, Any],
) -> None:
    """Add the event to the session. The route commits once, so the event and the change
    it describes are written (or rolled back) together."""
    session.add(
        AuditEvent(
            team_id=team_id,
            actor_id=actor.id,
            at=at,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details,
        )
    )


def _month_day(day: str) -> str:
    """ "2026-11-02" -> "Nov 2" (dates are shown via the Scorecard's MONTHS, no strftime)."""
    from app.services.scorecard import MONTHS

    # Imported here, not at the top: the scorecard services import this module's record()
    # (the one edge the import cycle cannot carry), the same deferred import add_issue_todo
    # uses for todo_views.
    parsed = date.fromisoformat(day)
    return f"{MONTHS[parsed.month - 1]} {parsed.day}"


def _score_week(details: dict[str, Any]) -> str:
    """The "Measurable, week of Nov 2" prefix both score actions share."""
    return f"{details['measurable_name']}, week of {_month_day(details['week_start'])}"


def _priority_was(previous: str | None) -> str:
    return "(was none)" if previous is None else f"(was {previous})"


def _issue_source_suffix(source: dict[str, Any] | None) -> str:
    if source is None:
        return ""
    if source["kind"] == "scorecard":
        return " from the Scorecard"
    if source["kind"] == "rock":
        return " from a Rock"
    return " from a To-Do"


def describe(action: str, details: dict[str, Any], *, actor_id: str | None = None) -> str:
    """The sentence after the actor's name. Pure: stored action and details only.

    `actor_id` (the event's actor, passed by the route) is needed only by `meeting.ended`,
    whose closing note depends on whether the actor was the facilitator.
    """
    if action == "score.set":
        previous = details["previous"]
        was = "(was empty)" if previous is None else f"(was {previous})"
        return f"set {_score_week(details)} to {details['value']} {was}"
    if action == "score.cleared":
        return f"cleared {_score_week(details)} (was {details['previous']})"
    if action == "issue.created":
        return f'created the Issue "{details["title"]}"{_issue_source_suffix(details["source"])}'
    if action == "issue.priority_set":
        to = details["to"]
        if to is None:
            return f'cleared the priority of "{details["title"]}" (was {details["from"]})'
        return f'set the priority of "{details["title"]}" to {to} {_priority_was(details["from"])}'
    if action == "issue.solved":
        return f'solved "{details["title"]}"'
    if action == "todo.created":
        return (
            f'added the To-Do "{details["title"]}" for {details["owner_name"]}, '
            f"due {_month_day(details['due_date'])}"
        )
    if action == "todo.done":
        return f'marked "{details["title"]}" done'
    if action == "todo.reopened":
        return f'marked "{details["title"]}" not done'
    if action == "meeting.started":
        return "started the meeting"
    if action == "meeting.joined":
        return "joined the meeting"
    if action == "meeting.advanced":
        return f"moved the meeting to {SECTION_TITLES[details['to']]}"
    if action == "meeting.rated":
        previous = details["previous"]
        was = "" if previous is None else f" (was {previous})"
        return f"rated the meeting {details['rating']}{was}"
    if action == "meeting.ended":
        summary = "ended the meeting"
        section = details["section"]
        if section != "conclude":
            summary += f" early, in {SECTION_TITLES[section]}"
        # Only for rows recorded while admins could end someone else's meeting (Phase 6;
        # reverted in Phase 8, so the API now refuses it). Rows are append-only and outlive
        # code changes, so older entries keep reading correctly.
        if actor_id is not None and actor_id != details["facilitator_id"]:
            summary += f" ({details['facilitator_name']} was facilitating)"
        return summary
    return action


def summary_of(action: str, details: dict[str, Any], *, actor_id: str | None = None) -> str:
    """`describe`, but never failing: rows are append-only and outlive code changes, so an
    event whose stored shape no longer matches falls back to its bare action name."""
    try:
        return describe(action, details, actor_id=actor_id)
    except (KeyError, TypeError, ValueError):
        return action
