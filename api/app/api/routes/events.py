"""GET /api/teams/{team_id}/events: the team's live stream as Server-Sent Events (spec 2b).

How a browser uses it: `EventSource` opens this URL and keeps it open. The server sends `hello`
with the current meeting, then one message per change, plus a `: ping` comment when idle. If the
connection drops, the browser reconnects on its own (after `retry: 2000`) and gets a fresh
`hello`, so nothing has to be replayed from the server.

Order matters in `stream_team_events`:
1. Authorization runs first (`TeamRead`), so a refused request gets a normal JSON 401/403.
2. The request's database session is closed before streaming. A stream can stay open for hours,
   and holding a pooled connection for that long would starve the pool.
3. Inside the stream, the subscription is made before `hello` is built, so no change can fall
   between the two. Both happen inside the generator, so its `finally` always unsubscribes: when
   the browser disconnects, Starlette cancels the generator.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.deps import ClockDep, SessionDep, TeamRead
from app.domain.timeutil import format_utc
from app.realtime import broker as broker_module
from app.realtime.broker import Broker, format_sse, get_broker
from app.schemas.meta import ErrorResponse
from app.services.meetings import active_meeting, meeting_state

router = APIRouter(tags=["events"])

RETRY_MILLISECONDS = 2000


@router.get(
    "/teams/{team_id}/events",
    operation_id="streamTeamEvents",
    summary="Live team updates as Server-Sent Events",
    response_class=StreamingResponse,
    responses={
        200: {
            "content": {"text/event-stream": {}},
            "description": "A stream of `retry`, `hello`, `meeting`, `invalidate`, `resync` "
            "events and `: ping` comments.",
        },
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
)
async def stream_team_events(
    request: Request,
    access: TeamRead,
    session: SessionDep,
    clock: ClockDep,
    broker: Annotated[Broker, Depends(get_broker)],
) -> StreamingResponse:
    team_id = access.team.id
    await session.close()  # do not hold a pooled connection while the stream is open
    sessionmaker = request.app.state.sessionmaker

    async def messages() -> AsyncIterator[str]:
        subscription = broker.subscribe(team_id)
        try:
            hello = await _hello(sessionmaker, team_id, clock.now())
            yield f"retry: {RETRY_MILLISECONDS}\n\n"
            yield format_sse("hello", hello)
            while True:
                try:
                    message = await asyncio.wait_for(
                        subscription.queue.get(), broker_module.HEARTBEAT_SECONDS
                    )
                except TimeoutError:
                    yield ": ping\n\n"
                    continue
                yield message
        finally:
            broker.unsubscribe(subscription)

    return StreamingResponse(
        messages(),
        media_type="text/event-stream",
        # no-transform: proxies (e.g. the Next.js dev server) must not gzip the stream, which
        # would buffer it until the end.
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


async def _hello(
    sessionmaker: async_sessionmaker[AsyncSession], team_id: str, now: datetime
) -> dict[str, Any]:
    """The first message: the server's clock and the team's running meeting (or null)."""
    async with sessionmaker() as session:
        meeting = await active_meeting(session, team_id)
        state = None if meeting is None else await meeting_state(session, meeting, now)
    return {
        "server_now": format_utc(now),
        "meeting": None if state is None else state.model_dump(mode="json"),
    }
