"""Audit trail I/O: one recorded change, and one page of them, newest first (spec 7b)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.schemas.common import UserRef


class AuditEventOut(BaseModel):
    """One recorded change: who did it, when, to what, and the stored snapshot (`details`)
    turned into a readable sentence (`summary`)."""

    id: int
    at: datetime
    actor: UserRef
    action: str
    target_type: str
    target_id: str
    details: dict[str, Any]
    summary: str


class AuditPage(BaseModel):
    events: list[AuditEventOut]
    """The id to pass as `before` for the next, older page; null when this was the last one."""
    next_before: int | None
