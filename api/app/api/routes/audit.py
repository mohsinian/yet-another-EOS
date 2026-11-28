"""Audit trail route: a team's recorded changes, newest first (admins only, spec 7b)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.deps import SessionDep, TeamAdmin
from app.models import AuditEvent, User
from app.schemas.audit import AuditEventOut, AuditPage
from app.schemas.common import UserRef
from app.schemas.meta import ErrorResponse
from app.services.audit import summary_of

router = APIRouter(tags=["audit"])

ERRORS = {
    401: {"model": ErrorResponse},
    403: {"model": ErrorResponse},
    404: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
}


@router.get(
    "/teams/{team_id}/audit",
    operation_id="listAuditEvents",
    summary="The team's audit trail, newest first (admins only)",
    responses=ERRORS,
)
async def list_audit_events(
    access: TeamAdmin,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    before: Annotated[int | None, Query(description="Only events with a smaller id")] = None,
) -> AuditPage:
    """One page of the team's events, newest (largest id) first. `before` asks for the
    page older than that id, so paging never shifts under a live team."""
    query = (
        select(AuditEvent, User)
        .join(User, User.id == AuditEvent.actor_id)
        .where(AuditEvent.team_id == access.team.id)
        .order_by(AuditEvent.id.desc())
        .limit(limit)
    )
    if before is not None:
        query = query.where(AuditEvent.id < before)
    rows = (await session.execute(query)).all()
    events = [
        AuditEventOut(
            id=event.id,
            at=event.at,
            actor=UserRef(id=actor.id, name=actor.name),
            action=event.action,
            target_type=event.target_type,
            target_id=event.target_id,
            details=event.details,
            summary=summary_of(event.action, event.details, actor_id=event.actor_id),
        )
        for event, actor in rows
    ]
    # A full page may have an older one behind it; anything short of a full page is the end.
    return AuditPage(events=events, next_before=events[-1].id if len(events) == limit else None)
