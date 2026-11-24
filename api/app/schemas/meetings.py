"""Request and response models for the Level 10 meeting endpoints and the SSE `meeting` event.

Input models forbid unknown fields, so a typo in a request body is a 422 instead of being
silently ignored. Output models are what the browser renders; the summary mirrors the frozen
dict that `app/services/meeting_summary.py` stores when a meeting ends.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.rules import MeasurableStatus
from app.schemas.auth import Role
from app.schemas.common import UserRef

Section = Literal["scorecard", "ids", "conclude"]


class AgendaItem(BaseModel):
    key: Section
    title: str
    planned_seconds: int


class Attendee(BaseModel):
    id: str
    name: str
    role: Role
    joined_at: datetime


class Rating(BaseModel):
    user: UserRef
    rating: int


class MeetingState(BaseModel):
    id: str
    team_id: str
    status: Literal["active", "ended"]
    facilitator: UserRef
    started_at: datetime
    ended_at: datetime | None
    section: Section
    section_started_at: datetime
    agenda: list[AgendaItem] = Field(description="Always the three sections, in order")
    section_elapsed_seconds: int = Field(description="Never negative; stops at ended_at")
    section_over_time: bool
    scorecard_week: date = Field(description="The last closed week when the meeting started")
    attendees: list[Attendee]
    ratings: list[Rating]
    average_rating: float | None
    server_now: datetime = Field(description="The app clock when this state was built")


class AdvanceRequest(BaseModel):
    """Optional double-click guard: move on only if the meeting is still in this section."""

    model_config = ConfigDict(extra="forbid")

    from_section: Section | None = None


class RatingRequest(BaseModel):
    # strict: "8" and 8.5 are rejected instead of being coerced to a whole number.
    model_config = ConfigDict(extra="forbid", strict=True)

    rating: int = Field(ge=1, le=10)


class SummaryMeasurable(BaseModel):
    id: str
    name: str
    unit: str
    owner: UserRef
    value: float | None
    status: MeasurableStatus


class SummaryIssue(BaseModel):
    id: str
    title: str
    resolution_note: str | None
    solved_at: datetime


class SummaryTodo(BaseModel):
    id: str
    title: str
    owner: UserRef
    due_date: date


class SummaryAttendee(BaseModel):
    id: str
    name: str
    role: Role


class SummaryRating(BaseModel):
    user_id: str
    name: str
    rating: int


class MeetingSummary(BaseModel):
    """Mirrors the dict `compute_summary()` stores on the meeting when it ends."""

    meeting_id: str
    team_id: str
    started_at: datetime
    ended_at: datetime
    facilitator: UserRef
    scorecard_week: date
    measurables: list[SummaryMeasurable]
    issues_solved: list[SummaryIssue]
    todos_created: list[SummaryTodo]
    attendees: list[SummaryAttendee]
    ratings: list[SummaryRating]
    rating: float | None
