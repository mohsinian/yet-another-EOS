"""Live updates: one LISTEN connection per API process, fanned out to open browser streams.

How it fits together:
1. A service changes data and calls `publish_*` inside its transaction. Postgres sends the
   notification on COMMIT, so a rolled-back change is never announced.
2. The broker holds one dedicated asyncpg connection that LISTENs on `CHANNEL`. Its callback
   only parses the payload and puts it on an internal queue (it must stay quick).
3. A single dispatch task takes events off that queue one at a time, in order. For a meeting
   event it reads the meeting and sends the whole state, so a browser never sees an older
   state after a newer one.
4. Each open `GET /events` stream owns a bounded queue (a `Subscription`). The dispatch task
   puts formatted SSE messages there. If a browser is too slow and its queue fills, the queue
   is emptied and replaced by one `resync`, so the browser refetches instead of the server
   buffering without limit.
5. If the LISTEN connection drops, the broker reconnects and sends `resync` to everyone,
   because events sent while it was down are gone.
"""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import suppress
from dataclasses import dataclass
from typing import Any

import asyncpg
from fastapi import Request
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.clock import Clock
from app.models import Meeting
from app.services.events import CHANNEL, TeamEvent
from app.services.meetings import meeting_state

log = logging.getLogger(__name__)

# Browsers send a comment line this often when nothing else was sent, so proxies keep the
# connection open. Tests monkeypatch this module attribute (the stream reads it on every wait).
HEARTBEAT_SECONDS = 15

_RECONNECT_FIRST_DELAY = 0.5
_RECONNECT_MAX_DELAY = 5.0
# Startup waits this long for LISTEN. Kept under asgi-lifespan's 5 s startup limit, so an app
# whose database is down still starts (tests/test_health.py relies on that).
_CONNECT_WAIT_SECONDS = 3.0


def format_sse(name: str, data: dict[str, Any]) -> str:
    """One Server-Sent Event: `event:` line, a one-line JSON `data:` line, a blank line."""
    payload = json.dumps(data, separators=(",", ":"))
    return f"event: {name}\ndata: {payload}\n\n"


RESYNC_MESSAGE = format_sse("resync", {})


@dataclass(eq=False)
class Subscription:
    """One open SSE stream. `eq=False` keeps identity semantics so it can live in a set."""

    team_id: str
    queue: asyncio.Queue[str]


class Broker:
    def __init__(
        self,
        database_url: str,
        sessionmaker: async_sessionmaker[AsyncSession],
        clock: Clock,
        *,
        queue_size: int = 100,
    ) -> None:
        # asyncpg wants a plain postgresql:// DSN, not SQLAlchemy's postgresql+asyncpg:// URL.
        self._dsn = (
            make_url(database_url)
            .set(drivername="postgresql")
            .render_as_string(hide_password=False)
        )
        self._sessionmaker = sessionmaker
        self._clock = clock
        self._queue_size = queue_size
        self._subscribers: dict[str, set[Subscription]] = {}
        self._events: asyncio.Queue[TeamEvent] = asyncio.Queue()
        self._connection: asyncpg.Connection | None = None
        self._connected = asyncio.Event()
        self._tasks: list[asyncio.Task[None]] = []

    @property
    def listening(self) -> bool:
        """True while the LISTEN connection is up."""
        return self._connection is not None

    async def start(self) -> None:
        """Start the connection and dispatch tasks, then wait briefly for LISTEN to be ready."""
        self._tasks = [
            asyncio.create_task(self._connection_loop(), name="broker-listen"),
            asyncio.create_task(self._dispatch_loop(), name="broker-dispatch"),
        ]
        try:
            await asyncio.wait_for(self._connected.wait(), _CONNECT_WAIT_SECONDS)
        except TimeoutError:
            # Keep running: the loop retries in the background. Events are only late, not lost.
            log.warning("broker is not listening yet; it keeps retrying in the background")

    async def stop(self) -> None:
        """Cancel the tasks and close the connection. Safe to call more than once."""
        tasks, self._tasks = self._tasks, []
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        connection, self._connection = self._connection, None
        if connection is not None and not connection.is_closed():
            with suppress(Exception):
                await connection.close()

    def subscribe(self, team_id: str) -> Subscription:
        subscription = Subscription(team_id=team_id, queue=asyncio.Queue(maxsize=self._queue_size))
        self._subscribers.setdefault(team_id, set()).add(subscription)
        return subscription

    def subscriber_count(self, team_id: str) -> int:
        """How many streams are open for a team (for tests and diagnostics)."""
        return len(self._subscribers.get(team_id, ()))

    def unsubscribe(self, subscription: Subscription) -> None:
        subscribers = self._subscribers.get(subscription.team_id)
        if subscribers is None:
            return
        subscribers.discard(subscription)
        if not subscribers:
            del self._subscribers[subscription.team_id]

    async def _connection_loop(self) -> None:
        """Keep one LISTEN connection alive, reconnecting with backoff when it drops."""
        delay = 0.0
        first_connect = True
        while True:
            if delay:
                await asyncio.sleep(delay)
            try:
                connection = await asyncpg.connect(self._dsn)
            except Exception as exc:  # network down, database restarting, wrong password...
                log.warning("broker could not connect: %s", exc)
                delay = min(max(delay * 2, _RECONNECT_FIRST_DELAY), _RECONNECT_MAX_DELAY)
                continue

            lost = asyncio.Event()

            def on_terminated(_: asyncpg.Connection, *, conn_lost: asyncio.Event = lost) -> None:
                self._connection = None
                conn_lost.set()

            connection.add_termination_listener(on_terminated)
            try:
                await connection.add_listener(CHANNEL, self._on_notify)
            except Exception as exc:
                log.warning("broker could not LISTEN: %s", exc)
                with suppress(Exception):
                    await connection.close()
                delay = min(max(delay * 2, _RECONNECT_FIRST_DELAY), _RECONNECT_MAX_DELAY)
                continue

            self._connection = connection
            self._connected.set()
            if not first_connect:
                # Events sent while we were disconnected are lost: tell every browser to refetch.
                self._send_to_all(RESYNC_MESSAGE)
            first_connect = False
            delay = _RECONNECT_FIRST_DELAY
            try:
                await lost.wait()
            finally:
                self._connection = None
                with suppress(Exception):
                    await connection.close()

    def _on_notify(
        self, _connection: asyncpg.Connection, _pid: int, _channel: str, payload: str
    ) -> None:
        """asyncpg calls this synchronously, so it only queues the event."""
        event = TeamEvent.from_json(payload)
        if event is not None:
            self._events.put_nowait(event)

    async def _dispatch_loop(self) -> None:
        """Handle events one at a time, in the order Postgres delivered them."""
        while True:
            event = await self._events.get()
            try:
                await self._dispatch(event)
            except Exception:
                # One bad event must not stop the loop: later events still reach browsers.
                log.exception("broker failed to handle a %s event", event.type)

    async def _dispatch(self, event: TeamEvent) -> None:
        if not self._subscribers.get(event.team_id):
            return  # nobody is watching this team
        if event.type == "invalidate":
            self._fan_out(
                event.team_id, format_sse("invalidate", {"resources": list(event.resources)})
            )
            return
        message = await self._meeting_message(event)
        if message is not None:
            self._fan_out(event.team_id, message)

    async def _meeting_message(self, event: TeamEvent) -> str | None:
        """The `meeting` event with the full current state, or None if the meeting is gone."""
        async with self._sessionmaker() as session:
            meeting = await session.get(Meeting, event.meeting_id)
            if meeting is None or meeting.team_id != event.team_id:
                return None
            state = await meeting_state(session, meeting, self._clock.now())
        return format_sse("meeting", {"meeting": state.model_dump(mode="json")})

    def _fan_out(self, team_id: str, message: str) -> None:
        for subscription in list(self._subscribers.get(team_id, ())):
            self._put(subscription, message)

    def _send_to_all(self, message: str) -> None:
        for subscribers in list(self._subscribers.values()):
            for subscription in list(subscribers):
                self._put(subscription, message)

    def _put(self, subscription: Subscription, message: str) -> None:
        try:
            subscription.queue.put_nowait(message)
        except asyncio.QueueFull:
            # The browser is too slow. Drop what it has missed and ask it to refetch everything.
            while not subscription.queue.empty():
                subscription.queue.get_nowait()
            subscription.queue.put_nowait(RESYNC_MESSAGE)


def get_broker(request: Request) -> Broker:
    """FastAPI dependency: the broker that the app's lifespan started."""
    broker: Broker = request.app.state.broker
    return broker
