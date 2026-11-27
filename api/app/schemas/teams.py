from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field

from app.schemas.auth import CompanyRef, Role


class TimeContextOut(BaseModel):
    """Server-computed calendar facts, so the browser never does week math."""

    now: datetime
    timezone: str
    today: date
    current_week: date = Field(description="Monday of the current week (company time)")
    last_closed_week: date = Field(description="Monday of the full week before the current one")
    current_quarter: str = Field(examples=["2026-Q4"])


class Member(BaseModel):
    id: str
    name: str
    role: Role


class Viewer(BaseModel):
    id: str
    role: Role
    can_write: bool


class TeamDetail(BaseModel):
    id: str
    name: str
    company: CompanyRef
    members: list[Member] = Field(description="Seeded members of the team, by name")
    owner_candidates: list[Member] = Field(
        description="Who can own To-Dos here: the team's admins and team members, plus every "
        "admin in the company (admins count as members of every team). By name."
    )
    viewer: Viewer
    context: TimeContextOut
