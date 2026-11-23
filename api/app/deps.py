"""Authorization, as FastAPI dependencies. Every team route depends on one of these.

- `current_user`  -> 401 unless the session cookie is valid and the user exists.
- `team_reader`   -> 403 unless the user is an admin or a member of the team.
- `team_writer`   -> team_reader + 403 for observers.

Non-admins get the same 403 for a team that doesn't exist as for one they can't open, so team
ids can't be probed.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Path, Request
from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import COOKIE_NAME, read_session
from app.clock import Clock, get_clock
from app.db import get_session
from app.errors import Forbidden, NotFound, Unauthenticated, UnsupportedMediaType
from app.models import Membership, Team, User

SessionDep = Annotated[AsyncSession, Depends(get_session)]
ClockDep = Annotated[Clock, Depends(get_clock)]

_WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


async def require_json_body(request: Request) -> None:
    """Mutations with a body must send JSON.

    Defence in depth against cross-site form posts (which can't send application/json without
    a CORS preflight); the SameSite=Lax cookie is the first line.
    """
    if request.method not in _WRITE_METHODS:
        return
    has_body = request.headers.get("content-length", "0") != "0" or (
        "transfer-encoding" in request.headers
    )
    if not has_body:
        return
    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type != "application/json":
        raise UnsupportedMediaType("Request bodies must be JSON (Content-Type: application/json)")


async def current_user(request: Request, session: SessionDep) -> User:
    token = request.cookies.get(COOKIE_NAME)
    user_id = read_session(token, request.app.state.settings.session_secret) if token else None
    user = await session.get(User, user_id) if user_id else None
    if user is None:
        raise Unauthenticated("Sign in to continue")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


@dataclass(frozen=True, slots=True)
class TeamAccess:
    team: Team
    user: User

    @property
    def can_write(self) -> bool:
        return self.user.role != "observer"


async def team_reader(
    user: CurrentUser,
    session: SessionDep,
    team_id: Annotated[str, Path(min_length=1, max_length=64)],
) -> TeamAccess:
    team = await session.get(Team, team_id)
    is_admin = user.role == "admin"
    if team is None or team.company_id != user.company_id:
        if is_admin:
            raise NotFound("Team not found")
        raise Forbidden("You don't have access to this team")
    if not is_admin:
        is_member = await session.scalar(
            select(exists().where(Membership.team_id == team.id, Membership.user_id == user.id))
        )
        if not is_member:
            raise Forbidden("You don't have access to this team")
    return TeamAccess(team=team, user=user)


async def team_writer(access: Annotated[TeamAccess, Depends(team_reader)]) -> TeamAccess:
    if not access.can_write:
        raise Forbidden("Observers can view this team but can't change anything")
    return access


TeamRead = Annotated[TeamAccess, Depends(team_reader)]
TeamWrite = Annotated[TeamAccess, Depends(team_writer)]
