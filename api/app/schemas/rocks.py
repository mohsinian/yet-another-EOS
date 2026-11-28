"""Rock I/O: the current quarter's Rocks with their Milestones (spec 2a)."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import UserRef


class Milestone(BaseModel):
    id: str
    title: str
    due_date: date
    done: bool
    past_due: bool = Field(description="Not done and due before today")


class Rock(BaseModel):
    id: str
    title: str
    owner: UserRef
    quarter: str
    set_status: Literal["on_track", "off_track", "complete"] = Field(
        description="The status the owner set"
    )
    status: Literal["on_track", "off_track", "complete"] = Field(
        description="Computed by the domain rule from set_status and Milestones"
    )
    progress_percent: int
    milestones: list[Milestone]
    open_issue_id: str | None = Field(description="The unsolved Issue made from this Rock, if any")
