"""Scorecard I/O: Measurables with their 13 weeks of scores, and the score entry body (spec 2a)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import UserRef


class Goal(BaseModel):
    """What a Measurable must reach. Only the bounds its `type` uses are set."""

    type: Literal["at_least", "at_most", "between", "exactly"]
    value: float | None = None
    min: float | None = None
    max: float | None = None


class ScoreCell(BaseModel):
    """One week of one Measurable on the Scorecard."""

    week_start: date
    value: float | None
    status: Literal["on_track", "off_track", "pending"]
    version: int = Field(description="0 when there is no score")
    open_issue_id: str | None = Field(description="The unsolved Issue made from this cell")


class MeasurableRow(BaseModel):
    id: str
    name: str
    unit: str
    owner: UserRef
    goal: Goal
    cells: list[ScoreCell] = Field(description="13 weeks, oldest first")


class Scorecard(BaseModel):
    weeks: list[date] = Field(description="The 13 Mondays shown, oldest first")
    current_week: date
    last_closed_week: date
    measurables: list[MeasurableRow]


class ScoreUpdate(BaseModel):
    """The score for one week. `value: null` clears it."""

    model_config = ConfigDict(extra="forbid")

    value: Decimal | None = Field(max_digits=16, decimal_places=4, allow_inf_nan=False)
