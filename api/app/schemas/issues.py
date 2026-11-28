"""Issue I/O: the Issue shape, and the bodies for creating, prioritising and solving (spec 2a).

`IssueSource` is a discriminated union on `kind`: the Scorecard cell, Rock or To-Do an Issue
was made from. `kind` has no default, so every variant says what it is, in the API responses
and in the generated OpenAPI (and therefore in the web client's types).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.common import UserRef


class ScorecardIssueSource(BaseModel):
    """The Scorecard cell an Issue was made from."""

    kind: Literal["scorecard"]
    measurable_id: str
    measurable_name: str
    week_start: date


class RockIssueSource(BaseModel):
    """The off-track Rock an Issue was made from."""

    kind: Literal["rock"]
    rock_id: str
    rock_title: str


class TodoIssueSource(BaseModel):
    """The overdue To-Do an Issue was made from."""

    kind: Literal["todo"]
    todo_id: str
    todo_title: str


IssueSource = Annotated[
    ScorecardIssueSource | RockIssueSource | TodoIssueSource, Field(discriminator="kind")
]


class Issue(BaseModel):
    id: str
    title: str
    owner: UserRef
    priority: int | None
    created_at: datetime
    solved_at: datetime | None
    resolution_note: str | None
    source: IssueSource | None
    version: int


class IssueCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    priority: int | None = Field(default=None, ge=1, le=5)


class IssueUpdate(BaseModel):
    """Set or clear the priority. The key is required; null clears it."""

    model_config = ConfigDict(extra="forbid")

    priority: int | None = Field(..., ge=1, le=5)


class IssueSolve(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resolution_note: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
    ]
