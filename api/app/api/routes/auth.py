from __future__ import annotations

from fastapi import APIRouter, Request, Response
from sqlalchemy import select

from app.auth import clear_session_cookie, issue_session, set_session_cookie
from app.deps import CurrentUser, SessionDep
from app.errors import NotFound
from app.models import User
from app.schemas.auth import CompanyRef, LoginRequest, LoginUser, Me, Role, TeamRef, UserSummary
from app.schemas.meta import ErrorResponse
from app.services.teams import ROLE_ORDER, accessible_teams, company_of, teams_by_user

router = APIRouter(tags=["auth"])


@router.get(
    "/auth/users", operation_id="listLoginUsers", summary="Seeded users for the sign-in switcher"
)
async def list_login_users(session: SessionDep) -> list[LoginUser]:
    users = (await session.scalars(select(User))).all()
    teams = await teams_by_user(session)
    ordered = sorted(users, key=lambda u: (ROLE_ORDER[u.role], u.name))
    return [
        LoginUser(
            id=u.id,
            name=u.name,
            role=Role(u.role),
            teams=[TeamRef(id=t.id, name=t.name) for t in teams.get(u.id, [])],
        )
        for u in ordered
    ]


@router.post(
    "/auth/login",
    operation_id="login",
    summary="Sign in as a seeded user; sets the httpOnly `eos_session` cookie",
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def login(
    body: LoginRequest, request: Request, response: Response, session: SessionDep
) -> Me:
    user = await session.get(User, body.user_id)
    if user is None:
        raise NotFound("Unknown user")
    settings = request.app.state.settings
    set_session_cookie(
        response, issue_session(user.id, settings.session_secret), secure=settings.cookie_secure
    )
    return await build_me(session, user)


@router.post(
    "/auth/logout", operation_id="logout", status_code=204, summary="Clear the session cookie"
)
async def logout(request: Request) -> Response:
    response = Response(status_code=204)
    clear_session_cookie(response, secure=request.app.state.settings.cookie_secure)
    return response


@router.get(
    "/me",
    operation_id="getMe",
    summary="The signed-in user and the teams they can open",
    responses={401: {"model": ErrorResponse}},
)
async def get_me(user: CurrentUser, session: SessionDep) -> Me:
    return await build_me(session, user)


async def build_me(session: SessionDep, user: User) -> Me:
    company = await company_of(session, user.company_id)
    return Me(
        user=UserSummary(id=user.id, name=user.name, email=user.email, role=Role(user.role)),
        company=CompanyRef(id=company.id, name=company.name, timezone=company.timezone),
        teams=[TeamRef(id=t.id, name=t.name) for t in await accessible_teams(session, user)],
    )
