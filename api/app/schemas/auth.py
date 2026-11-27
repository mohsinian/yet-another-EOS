from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Role(StrEnum):
    admin = "admin"
    team_member = "team_member"
    observer = "observer"


class TeamRef(BaseModel):
    id: str
    name: str


class CompanyRef(BaseModel):
    id: str
    name: str
    timezone: str


class UserSummary(BaseModel):
    id: str
    name: str
    email: str
    role: Role


class LoginUser(BaseModel):
    id: str
    name: str
    role: Role
    teams: list[TeamRef]


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(min_length=1, max_length=64)


class Me(BaseModel):
    user: UserSummary
    company: CompanyRef
    teams: list[TeamRef] = Field(description="Teams the user can open, by name. Admins get all.")
