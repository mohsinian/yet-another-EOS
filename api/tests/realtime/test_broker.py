"""The broker against real Postgres: LISTEN, fan-out, ordering, overflow and reconnects.

Every wait has a timeout, and every broker is stopped in a `finally` or fixture teardown.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.clock import FixedClock
from app.db import make_sessionmaker
from app.models import Meeting, MeetingAttendee
from app.realtime.broker import Broker, Subscription
from app.services.events import publish_invalidate, publish_meeting

WAIT = 2.0


@pytest.fixture
async def broker(
    migrated_database: str, engine: AsyncEngine, clock: FixedClock
) -> AsyncIterator[Broker]:
    broker = Broker(migrated_database, make_sessionmaker(engine), clock)
    await broker.start()
    try:
        yield broker
    finally:
        await broker.stop()


async def next_message(subscription: Subscription, within: float = WAIT) -> str:
    return await asyncio.wait_for(subscription.queue.get(), within)


def parse(message: str) -> tuple[str, dict]:
    """`event: NAME` + `data: JSON` (one line each) -> (NAME, parsed JSON)."""
    lines = message.strip("\n").split("\n")
    assert len(lines) == 2, message
    assert lines[0].startswith("event: ")
    assert lines[1].startswith("data: ")
    return lines[0][len("event: ") :], json.loads(lines[1][len("data: ") :])


async def add_meeting(session: AsyncSession, clock: FixedClock) -> str:
    """Insert a running meeting for u2 in team_lead (flushed, not committed)."""
    meeting = Meeting(
        team_id="team_lead",
        facilitator_id="u2",
        started_at=clock.now(),
        ended_at=None,
        current_section="scorecard",
        section_started_at=clock.now(),
    )
    session.add(meeting)
    await session.flush()
    session.add(MeetingAttendee(meeting_id=meeting.id, user_id="u2", joined_at=clock.now()))
    await session.flush()
    return meeting.id


async def test_invalidate_reaches_only_the_right_team(broker, session):
    lead = broker.subscribe("team_lead")
    sales = broker.subscribe("team_sales")
    try:
        await publish_invalidate(session, "team_sales", "todos")
        await session.commit()
        await publish_invalidate(session, "team_lead", "issues")
        await session.commit()

        assert parse(await next_message(lead)) == ("invalidate", {"resources": ["issues"]})
        # Events are handled in order, so the sales event (sent first) is already queued.
        assert parse(await next_message(sales)) == ("invalidate", {"resources": ["todos"]})
        assert sales.queue.empty()
    finally:
        broker.unsubscribe(lead)
        broker.unsubscribe(sales)


async def test_meeting_event_carries_the_full_state(broker, session, clock):
    lead = broker.subscribe("team_lead")
    try:
        meeting_id = await add_meeting(session, clock)
        await publish_meeting(session, "team_lead", meeting_id)
        await session.commit()

        name, data = parse(await next_message(lead))
        assert name == "meeting"
        assert data["meeting"]["id"] == meeting_id
        assert data["meeting"]["section"] == "scorecard"
        assert data["meeting"]["status"] == "active"
    finally:
        broker.unsubscribe(lead)


async def test_three_meeting_events_from_one_transaction_arrive_in_order(broker, session, clock):
    # Postgres drops identical NOTIFY payloads sent in one transaction, so the three events
    # name three different meetings (two seeded ones and a new one).
    lead = broker.subscribe("team_lead")
    try:
        new_id = await add_meeting(session, clock)
        for meeting_id in ("mt1", "mt2", new_id):
            await publish_meeting(session, "team_lead", meeting_id)
        await session.commit()

        received = [parse(await next_message(lead))[1]["meeting"]["id"] for _ in range(3)]
        assert received == ["mt1", "mt2", new_id]
    finally:
        broker.unsubscribe(lead)


async def test_a_slow_subscriber_gets_one_resync_instead_of_a_backlog(
    migrated_database, engine, clock, session
):
    broker = Broker(migrated_database, make_sessionmaker(engine), clock, queue_size=2)
    await broker.start()
    try:
        slow = broker.subscribe("team_lead")  # never read in this test
        for _ in range(5):
            await publish_invalidate(session, "team_lead", "issues")
            await session.commit()

        # Wait (bounded) until the queue stops changing, i.e. all five events were handled.
        async def until_quiet() -> None:
            last = -1
            while True:
                await asyncio.sleep(0.2)
                if slow.queue.qsize() == last:
                    return
                last = slow.queue.qsize()

        await asyncio.wait_for(until_quiet(), WAIT * 5)
        messages = []
        while not slow.queue.empty():
            messages.append(slow.queue.get_nowait())
        assert [parse(m)[0] for m in messages] == ["resync"]
    finally:
        await broker.stop()


async def test_reconnect_announces_resync_and_keeps_delivering(broker, session):
    lead = broker.subscribe("team_lead")
    try:
        assert broker.listening
        pid = broker._connection.get_server_pid()
        await session.execute(text("SELECT pg_terminate_backend(:pid)"), {"pid": pid})
        await session.commit()

        assert parse(await next_message(lead, within=10)) == ("resync", {})

        async def listening_again() -> None:
            # The broker has no event to wait on for this, so poll (bounded by wait_for below).
            while not broker.listening:  # noqa: ASYNC110
                await asyncio.sleep(0.05)

        await asyncio.wait_for(listening_again(), 10)

        await publish_invalidate(session, "team_lead", "rocks")
        await session.commit()
        assert parse(await next_message(lead)) == ("invalidate", {"resources": ["rocks"]})
    finally:
        broker.unsubscribe(lead)


async def test_unsubscribe_stops_delivery(broker, session):
    lead = broker.subscribe("team_lead")
    broker.unsubscribe(lead)
    await publish_invalidate(session, "team_lead", "issues")
    await session.commit()
    await asyncio.sleep(0.5)  # nothing to wait on: the subscriber is gone, so nothing arrives
    assert lead.queue.empty()


async def test_stop_is_idempotent(migrated_database, engine, clock):
    broker = Broker(migrated_database, make_sessionmaker(engine), clock)
    await broker.start()
    await broker.stop()
    await broker.stop()
    assert broker.listening is False
