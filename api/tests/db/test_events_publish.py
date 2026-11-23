"""Team events reach LISTENers only when the transaction that published them commits."""

from __future__ import annotations

import asyncio

import asyncpg
import pytest
from sqlalchemy.engine import make_url

from app.services.events import CHANNEL, TeamEvent, publish_invalidate, publish_meeting


@pytest.fixture
async def listener(migrated_database: str):
    """An asyncpg connection LISTENing on the events channel; yields the received payloads."""
    dsn = make_url(migrated_database).set(drivername="postgresql").render_as_string(False)
    connection = await asyncpg.connect(dsn)
    received: asyncio.Queue[str] = asyncio.Queue()
    await connection.add_listener(CHANNEL, lambda *args: received.put_nowait(args[3]))
    try:
        yield received
    finally:
        await connection.close()


async def test_events_are_delivered_after_commit(session, listener):
    await publish_invalidate(session, "team_lead", "todos", "issues", "todos")
    await publish_meeting(session, "team_lead", "mt9")
    assert listener.empty()  # nothing is sent before the commit
    await session.commit()

    first = TeamEvent.from_json(await asyncio.wait_for(listener.get(), timeout=2))
    second = TeamEvent.from_json(await asyncio.wait_for(listener.get(), timeout=2))
    # resources are de-duplicated and listed in a fixed order
    assert first == TeamEvent(team_id="team_lead", type="invalidate", resources=("issues", "todos"))
    assert second == TeamEvent(team_id="team_lead", type="meeting", meeting_id="mt9")


async def test_rolled_back_changes_send_nothing(session, listener):
    await publish_invalidate(session, "team_lead", "scorecard")
    await session.rollback()
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(listener.get(), timeout=0.5)


@pytest.mark.parametrize(
    "raw",
    [
        "not json",
        "{}",
        '{"team_id": 1, "type": "invalidate", "resources": []}',
        '{"team_id": "t", "type": "meeting", "meeting_id": null}',
        '{"team_id": "t", "type": "something-else"}',
    ],
)
def test_malformed_payloads_are_ignored(raw):
    assert TeamEvent.from_json(raw) is None


def test_unknown_resources_are_dropped():
    event = TeamEvent.from_json('{"team_id":"t","type":"invalidate","resources":["todos","x"]}')
    assert event == TeamEvent(team_id="t", type="invalidate", resources=("todos",))
