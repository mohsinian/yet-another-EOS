"""The /api router: every route group is included here, in one plain list.

`require_json_body` runs before every route: a mutation that carries a body must send JSON.
"""

from fastapi import APIRouter, Depends

from app.api.routes import auth, events, health, issues, meetings, rocks, scorecard, teams, todos
from app.deps import require_json_body

api_router = APIRouter(prefix="/api", dependencies=[Depends(require_json_body)])
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(teams.router)
api_router.include_router(scorecard.router)
api_router.include_router(issues.router)
api_router.include_router(todos.router)
api_router.include_router(rocks.router)
api_router.include_router(meetings.router)
api_router.include_router(events.router)
