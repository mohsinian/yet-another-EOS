"""GET /api/teams/{team_id}/events: the team's Server-Sent Events stream (spec 2b)."""

from fastapi import APIRouter

router = APIRouter(tags=["events"])
