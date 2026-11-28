"""The /api router: every route group is included here, in one plain list.

Two checks run before every route: a mutation must come from this app's own pages
(`reject_cross_site_writes`), and one that carries a body must send JSON (`require_json_body`).
"""

from fastapi import APIRouter, Depends

from app.api.routes import (
    audit,
    auth,
    events,
    health,
    issues,
    meetings,
    rocks,
    scorecard,
    teams,
    todos,
)
from app.deps import reject_cross_site_writes, require_json_body

api_router = APIRouter(
    prefix="/api",
    dependencies=[Depends(reject_cross_site_writes), Depends(require_json_body)],
)
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(teams.router)
api_router.include_router(scorecard.router)
api_router.include_router(issues.router)
api_router.include_router(todos.router)
api_router.include_router(rocks.router)
api_router.include_router(meetings.router)
api_router.include_router(audit.router)
api_router.include_router(events.router)
