"""Level 10 meetings: start, join, advance, rate, end, and the frozen summary (spec 2b).

Routes stay thin: they check the caller's access (`TeamRead` / `TeamWrite`), call one service
function, build the state, and commit once. The business rules live in `app/services/meetings.py`.
Every change publishes a `meeting` event inside the transaction, so other browsers hear about it
when the commit happens. `/meetings/active` is declared before `/meetings/{meeting_id}` so the
word "active" is not read as an id.

A command's response is stamped (`server_now`) with the clock read again after the service ran.
The service may have waited on the meeting's row lock behind a teammate's change; stamped with
the earlier time, the response would look older than the state the stream sent in between, and
the browser, which keeps the newest state, would drop the caller's own change.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.deps import ClockDep, SessionDep, TeamRead, TeamWrite
from app.schemas.meetings import AdvanceRequest, MeetingState, MeetingSummary, RatingRequest
from app.schemas.meta import ErrorResponse
from app.services.meetings import (
    active_meeting,
    advance_meeting,
    end_meeting,
    join_meeting,
    load_meeting,
    meeting_state,
    rate_meeting,
    start_meeting,
    stored_summary,
)

router = APIRouter(tags=["meetings"])

MEETING_ERRORS = {
    401: {"model": ErrorResponse},
    403: {"model": ErrorResponse},
    404: {"model": ErrorResponse},
    409: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
}


@router.get(
    "/teams/{team_id}/meetings/active",
    operation_id="getActiveMeeting",
    summary="The running meeting of this team, or null",
    responses=MEETING_ERRORS,
)
async def get_active_meeting(
    access: TeamRead, session: SessionDep, clock: ClockDep
) -> MeetingState | None:
    meeting = await active_meeting(session, access.team.id)
    if meeting is None:
        return None
    return await meeting_state(session, meeting, clock.now())


@router.post(
    "/teams/{team_id}/meetings",
    operation_id="startMeeting",
    summary="Start a meeting; the caller becomes its facilitator",
    status_code=201,
    responses=MEETING_ERRORS,
)
async def start(access: TeamWrite, session: SessionDep, clock: ClockDep) -> MeetingState:
    now = clock.now()
    meeting = await start_meeting(session, access.team, access.user, now)
    state = await meeting_state(session, meeting, now)
    await session.commit()
    return state


@router.get(
    "/teams/{team_id}/meetings/{meeting_id}",
    operation_id="getMeeting",
    summary="One meeting, running or ended",
    responses=MEETING_ERRORS,
)
async def get_meeting(
    meeting_id: str, access: TeamRead, session: SessionDep, clock: ClockDep
) -> MeetingState:
    meeting = await load_meeting(session, access.team.id, meeting_id)
    return await meeting_state(session, meeting, clock.now())


@router.post(
    "/teams/{team_id}/meetings/{meeting_id}/join",
    operation_id="joinMeeting",
    summary="Join a running meeting as an attendee (observers can join too)",
    responses=MEETING_ERRORS,
)
async def join(
    meeting_id: str, access: TeamRead, session: SessionDep, clock: ClockDep
) -> MeetingState:
    now = clock.now()
    meeting = await join_meeting(session, access.team.id, meeting_id, access.user, now)
    state = await meeting_state(session, meeting, clock.now())  # after the lock (module docstring)
    await session.commit()
    return state


@router.post(
    "/teams/{team_id}/meetings/{meeting_id}/advance",
    operation_id="advanceMeeting",
    summary="Move to the next section (facilitator only)",
    responses=MEETING_ERRORS,
)
async def advance(
    meeting_id: str,
    access: TeamWrite,
    session: SessionDep,
    clock: ClockDep,
    body: AdvanceRequest | None = None,
) -> MeetingState:
    now = clock.now()
    from_section = body.from_section if body is not None else None
    meeting = await advance_meeting(
        session, access.team.id, meeting_id, access.user, from_section, now
    )
    state = await meeting_state(session, meeting, clock.now())  # after the lock (module docstring)
    await session.commit()
    return state


@router.put(
    "/teams/{team_id}/meetings/{meeting_id}/rating",
    operation_id="rateMeeting",
    summary="Rate the meeting from 1 to 10 in Conclude (attendees only)",
    responses=MEETING_ERRORS,
)
async def rate(
    meeting_id: str,
    body: RatingRequest,
    access: TeamWrite,
    session: SessionDep,
    clock: ClockDep,
) -> MeetingState:
    now = clock.now()
    meeting = await rate_meeting(session, access.team.id, meeting_id, access.user, body.rating, now)
    state = await meeting_state(session, meeting, clock.now())  # after the lock (module docstring)
    await session.commit()
    return state


@router.post(
    "/teams/{team_id}/meetings/{meeting_id}/end",
    operation_id="endMeeting",
    summary="End the meeting and freeze its summary (facilitator or admin)",
    responses=MEETING_ERRORS,
)
async def end(
    meeting_id: str, access: TeamWrite, session: SessionDep, clock: ClockDep
) -> MeetingState:
    now = clock.now()
    meeting = await end_meeting(session, access.team.id, meeting_id, access.user, now)
    state = await meeting_state(session, meeting, clock.now())  # after the lock (module docstring)
    await session.commit()
    return state


@router.get(
    "/teams/{team_id}/meetings/{meeting_id}/summary",
    operation_id="getMeetingSummary",
    summary="The frozen summary of an ended meeting",
    responses=MEETING_ERRORS,
)
async def get_summary(meeting_id: str, access: TeamRead, session: SessionDep) -> MeetingSummary:
    meeting = await load_meeting(session, access.team.id, meeting_id)
    return stored_summary(meeting)
