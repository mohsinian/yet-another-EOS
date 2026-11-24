"""Issue I/O: the Issue shape, and the bodies for creating, prioritising and solving (spec 2a)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.common import UserRef


class IssueSource(BaseModel):
    """The Scorecard cell an Issue was made from."""

    measurable_id: str
    measurable_name: str
    week_start: date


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
