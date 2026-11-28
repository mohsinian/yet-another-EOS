"""Level 10 meetings: the state machine behind the /meetings endpoints.

A meeting moves through three sections (Scorecard, IDS, Conclude) and then ends. The server owns
the state and the timer: `section_elapsed_seconds` is computed from `section_started_at` and the
app clock, so a reload or a late joiner just re-reads the same numbers.

Rules here:
- Services never commit. They flush, and they call `publish_meeting` so Postgres sends the
  change to other browsers when the route's transaction commits.
- Every lookup is scoped to the team, so a meeting id from another team is a 404.
- Rows are locked (`FOR UPDATE`) before a change that depends on the current section, so two
  clicks at the same moment cannot both move the meeting on.
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.rules import meeting_rating, meeting_scorecard_week
from app.errors import Conflict, Forbidden, NotFound
from app.models import Company, Meeting, MeetingAttendee, MeetingRating, Team, User
from app.schemas.auth import Role
from app.schemas.common import UserRef
from app.schemas.meetings import AgendaItem, Attendee, MeetingState, MeetingSummary, Rating
from app.services import audit
from app.services.events import publish_meeting
from app.services.meeting_summary import compute_summary

# The agenda never changes: planned seconds are what the timer compares against.
AGENDA: list[AgendaItem] = [
    AgendaItem(key="scorecard", title="Scorecard", planned_seconds=300),
    AgendaItem(key="ids", title="IDS", planned_seconds=3600),
    AgendaItem(key="conclude", title="Conclude", planned_seconds=600),
]
SECTIONS = tuple(item.key for item in AGENDA)

ACTIVE_MEETING_MESSAGE = "A meeting is already running for this team"


def planned_seconds(section: str) -> int:
    return next(item.planned_seconds for item in AGENDA if item.key == section)


async def load_meeting(
    session: AsyncSession, team_id: str, meeting_id: str, *, lock: bool = False
) -> Meeting:
    """The meeting if it belongs to this team, else 404.

    `lock=True` takes a row lock and re-reads the row, so the caller sees the latest committed
    section after any concurrent change has finished.
    """
    query = select(Meeting).where(Meeting.id == meeting_id, Meeting.team_id == team_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    meeting = await session.scalar(query)
    if meeting is None:
        raise NotFound("Meeting not found")
    return meeting


async def active_meeting(session: AsyncSession, team_id: str) -> Meeting | None:
    return await session.scalar(
        select(Meeting).where(Meeting.team_id == team_id, Meeting.ended_at.is_(None))
    )


async def start_meeting(session: AsyncSession, team: Team, user: User, now: datetime) -> Meeting:
    """Start a meeting and make the caller its facilitator and first attendee.

    Two people can click Start at the same moment, and both pass the pre-check below. What
    guarantees there is only one meeting is the unique index `uq_meetings_one_active_per_team`:
    the second insert fails at flush. The pre-check only gives the nice error in the normal case.
    """
    existing = await active_meeting(session, team.id)
    if existing is not None:
        raise _already_running(existing)

    meeting = Meeting(
        team_id=team.id,
        facilitator_id=user.id,
        started_at=now,
        ended_at=None,
        current_section=SECTIONS[0],
        section_started_at=now,
    )
    try:
        # A savepoint: if the insert fails, only the insert is undone and the session stays usable.
        async with session.begin_nested():
            session.add(meeting)
    except IntegrityError:
        # The other request won the race. Report its meeting, not a bare database error.
        winner = await active_meeting(session, team.id)
        if winner is None:
            raise  # not the one-active-meeting index: a real error, let the handler map it
        raise _already_running(winner) from None

    session.add(MeetingAttendee(meeting_id=meeting.id, user_id=user.id, joined_at=now))
    await session.flush()
    await audit.record(
        session,
        team_id=team.id,
        actor=user,
        at=now,
        action="meeting.started",
        target_type="meeting",
        target_id=meeting.id,
        details={},
    )
    await publish_meeting(session, team.id, meeting.id)
    return meeting


def _already_running(meeting: Meeting) -> Conflict:
    return Conflict(ACTIVE_MEETING_MESSAGE, details={"meeting_id": meeting.id})


async def join_meeting(
    session: AsyncSession, team_id: str, meeting_id: str, user: User, now: datetime
) -> Meeting:
    """Add the caller as an attendee. Joining twice is harmless: the first `joined_at` is kept.

    The row lock makes a join wait for an `end` running at the same moment, so nobody is added
    to a meeting whose summary has already been frozen.
    """
    meeting = await load_meeting(session, team_id, meeting_id, lock=True)
    if meeting.ended_at is not None:
        raise Conflict("The meeting has ended")
    inserted = await session.scalar(
        pg_insert(MeetingAttendee)
        .values(meeting_id=meeting.id, user_id=user.id, joined_at=now)
        .on_conflict_do_nothing(index_elements=["meeting_id", "user_id"])
        .returning(MeetingAttendee.user_id)
    )
    if inserted is not None:  # a second join is a no-op: no event, no audit row
        await audit.record(
            session,
            team_id=team_id,
            actor=user,
            at=now,
            action="meeting.joined",
            target_type="meeting",
            target_id=meeting.id,
            details={},
        )
        await publish_meeting(session, team_id, meeting.id)
    return meeting


async def advance_meeting(
    session: AsyncSession,
    team_id: str,
    meeting_id: str,
    user: User,
    from_section: str | None,
    now: datetime,
) -> Meeting:
    """Move to the next section. Only the facilitator may, and only while not ended."""
    meeting = await load_meeting(session, team_id, meeting_id, lock=True)
    _require_facilitator(meeting, user, "Only the facilitator can move the meeting on")
    if meeting.ended_at is not None:
        raise Conflict("The meeting has ended")
    # A double click sends the same `from_section` twice; the second one finds it already moved.
    if from_section is not None and from_section != meeting.current_section:
        raise Conflict("The meeting has already moved on")
    index = SECTIONS.index(meeting.current_section)
    if index == len(SECTIONS) - 1:
        raise Conflict("Conclude is the last section; end the meeting instead")
    previous_section = meeting.current_section
    meeting.current_section = SECTIONS[index + 1]
    meeting.section_started_at = now
    await session.flush()
    await audit.record(
        session,
        team_id=team_id,
        actor=user,
        at=now,
        action="meeting.advanced",
        target_type="meeting",
        target_id=meeting.id,
        details={"from": previous_section, "to": meeting.current_section},
    )
    await publish_meeting(session, team_id, meeting.id)
    return meeting


async def rate_meeting(
    session: AsyncSession,
    team_id: str,
    meeting_id: str,
    user: User,
    rating: int,
    now: datetime,
) -> Meeting:
    """Record or change the caller's rating. Only attendees rate, only in Conclude.

    The row lock makes a rating wait for an `end` running at the same moment, so a rating can
    never be saved after the summary (which includes the average) has been frozen.
    """
    meeting = await load_meeting(session, team_id, meeting_id, lock=True)
    if meeting.ended_at is not None:
        raise Conflict("The meeting has ended")
    attendee = await session.get(MeetingAttendee, (meeting.id, user.id))
    if attendee is None:
        raise Forbidden("Join the meeting to rate it")
    if meeting.current_section != "conclude":
        raise Conflict("Ratings open in Conclude")
    previous = await session.scalar(
        select(MeetingRating.rating).where(
            MeetingRating.meeting_id == meeting.id, MeetingRating.user_id == user.id
        )
    )
    upsert = pg_insert(MeetingRating).values(
        meeting_id=meeting.id, user_id=user.id, rating=rating, rated_at=now
    )
    await session.execute(
        upsert.on_conflict_do_update(
            index_elements=["meeting_id", "user_id"],
            set_={"rating": upsert.excluded.rating, "rated_at": upsert.excluded.rated_at},
        )
    )
    if previous != rating:  # re-sending the same rating records nothing
        await audit.record(
            session,
            team_id=team_id,
            actor=user,
            at=now,
            action="meeting.rated",
            target_type="meeting",
            target_id=meeting.id,
            details={"rating": rating, "previous": previous},
        )
    await publish_meeting(session, team_id, meeting.id)
    return meeting


async def end_meeting(
    session: AsyncSession, team_id: str, meeting_id: str, user: User, now: datetime
) -> Meeting:
    """End the meeting and freeze its summary. The stored summary never changes afterwards.

    The facilitator ends it; an admin can too, so a meeting whose facilitator has left can't
    stay open for good (only one meeting per team can run).
    """
    meeting = await load_meeting(session, team_id, meeting_id, lock=True)
    if user.role != "admin":
        _require_facilitator(meeting, user, "Only the facilitator or an admin can end the meeting")
    if meeting.ended_at is not None:
        raise Conflict("The meeting has already ended")
    meeting.ended_at = now
    await session.flush()
    meeting.summary = await compute_summary(session, meeting)
    await session.flush()
    facilitator = await session.get(User, meeting.facilitator_id)
    assert facilitator is not None, "meetings always have a facilitator (FK)"
    await audit.record(
        session,
        team_id=team_id,
        actor=user,
        at=now,
        action="meeting.ended",
        target_type="meeting",
        target_id=meeting.id,
        details={
            "section": meeting.current_section,
            "facilitator_id": facilitator.id,
            "facilitator_name": facilitator.name,
        },
    )
    await publish_meeting(session, team_id, meeting.id)
    return meeting


def _require_facilitator(meeting: Meeting, user: User, message: str) -> None:
    if meeting.facilitator_id != user.id:
        raise Forbidden(message)


async def meeting_state(session: AsyncSession, meeting: Meeting, now: datetime) -> MeetingState:
    """Everything a browser needs to show the meeting, built from the database and `now`."""
    team = await session.get(Team, meeting.team_id)
    assert team is not None, "meetings always belong to a team (FK)"
    company = await session.get(Company, team.company_id)
    assert company is not None, "teams always belong to a company (FK)"
    facilitator = await session.get(User, meeting.facilitator_id)
    assert facilitator is not None, "meetings always have a facilitator (FK)"

    attendee_rows = await session.execute(
        select(MeetingAttendee.joined_at, User)
        .join(User, User.id == MeetingAttendee.user_id)
        .where(MeetingAttendee.meeting_id == meeting.id)
        .order_by(MeetingAttendee.joined_at, User.id)
    )
    rating_rows = await session.execute(
        select(MeetingRating.rating, User)
        .join(User, User.id == MeetingRating.user_id)
        .where(MeetingRating.meeting_id == meeting.id)
        .order_by(User.id)
    )
    ratings = [(row.rating, row.User) for row in rating_rows]
    # The timer stops at ended_at once the meeting is over; never report a negative time.
    end = meeting.ended_at or now
    elapsed = max(0, int((end - meeting.section_started_at).total_seconds()))
    planned = planned_seconds(meeting.current_section)
    average = meeting_rating([value for value, _ in ratings])

    return MeetingState(
        id=meeting.id,
        team_id=meeting.team_id,
        status="ended" if meeting.ended_at is not None else "active",
        facilitator=UserRef(id=facilitator.id, name=facilitator.name),
        started_at=meeting.started_at,
        ended_at=meeting.ended_at,
        section=meeting.current_section,
        section_started_at=meeting.section_started_at,
        agenda=AGENDA,
        section_elapsed_seconds=elapsed,
        section_over_time=elapsed > planned,
        scorecard_week=meeting_scorecard_week(meeting.started_at, ZoneInfo(company.timezone)),
        attendees=[
            Attendee(id=user.id, name=user.name, role=Role(user.role), joined_at=joined_at)
            for joined_at, user in attendee_rows.all()
        ],
        ratings=[
            Rating(user=UserRef(id=user.id, name=user.name), rating=value)
            for value, user in ratings
        ],
        average_rating=None if average is None else float(average),
        server_now=now,
    )


def stored_summary(meeting: Meeting) -> MeetingSummary:
    """The summary frozen when the meeting ended. It is never recomputed here."""
    if meeting.ended_at is None or meeting.summary is None:
        raise Conflict("The meeting hasn't ended yet")
    return MeetingSummary.model_validate(meeting.summary)
