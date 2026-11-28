"""To-Do I/O: the To-Do shape, its completion rate, and the bodies for adding and ticking."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.common import UserRef


class IssueRef(BaseModel):
    id: str
    title: str


class Todo(BaseModel):
    id: str
    title: str
    owner: UserRef
    due_date: date
    done_at: datetime | None
    created_at: datetime
    overdue: bool
    source_issue: IssueRef | None
    open_issue_id: str | None = Field(description="The unsolved Issue made from this To-Do, if any")


class TodoCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    owner_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]


class TodoUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    done: bool


class Completion(BaseModel):
    due: int
    done: int
    rate_percent: int
    meets_target: bool


class TodoCompletion(BaseModel):
    week_start: date
    target_percent: int
    completion: Completion | None = None
