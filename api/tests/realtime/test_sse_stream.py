"""The live stream over real HTTP: hello, meeting events, late joiners, heartbeats, pool use.

httpx's ASGI transport cannot stream an endless response, so these tests run uvicorn on a
random local port. The server task is always stopped in fixture teardown, and every read
has a timeout.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator

import httpx
import pytest
import uvicorn
from fastapi import FastAPI

from app.realtime import broker as broker_module

WAIT = 2.0


@pytest.fixture
async def base_url(app: FastAPI) -> AsyncIterator[str]:
    """Serve `app` (its lifespan is already running) on 127.0.0.1 and yield its base URL."""
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=0, lifespan="off", log_level="warning")
    )
    task = asyncio.create_task(server.serve())
    try:

        async def started() -> None:
            while not server.started:
                if task.done():
                    task.result()  # surface a startup error instead of waiting forever
                await asyncio.sleep(0.01)

        await asyncio.wait_for(started(), 5)
        port = server.servers[0].sockets[0].getsockname()[1]
        yield f"http://127.0.0.1:{port}"
    finally:
        # Streams are closed by the tests; force_exit stops uvicorn waiting for stragglers.
        server.should_exit = True
        server.force_exit = True
        try:
            await asyncio.wait_for(task, 5)
        except TimeoutError:
            task.cancel()


async def signed_in(base_url: str, user_id: str) -> httpx.AsyncClient:
    client = httpx.AsyncClient(base_url=base_url, timeout=httpx.Timeout(10))
    response = await client.post("/api/auth/login", json={"user_id": user_id})
    assert response.status_code == 200, response.text
    return client


class Stream:
    """Reads the SSE blocks of one open response. Each block ends with a blank line."""

    def __init__(self, response: httpx.Response) -> None:
        self._lines = response.aiter_lines()

    async def block(self, within: float = WAIT) -> dict:
        return await asyncio.wait_for(self._next_block(), within)

    async def _next_block(self) -> dict:
        lines: list[str] = []
        async for line in self._lines:
            if line == "":
                if lines:
                    return _parse(lines)
                continue
            lines.append(line)
        raise AssertionError("the stream ended")

    async def until(self, event: str, within: float = WAIT) -> dict:
        """The next block with this event name (other blocks are skipped)."""

        async def find() -> dict:
            while True:
                block = await self._next_block()
                if block["event"] == event:
                    return block

        return await asyncio.wait_for(find(), within)


def _parse(lines: list[str]) -> dict:
    if all(line.startswith(":") for line in lines):
        return {"event": "comment", "data": lines[0]}
    if lines[0].startswith("retry:"):
        return {"event": "retry", "data": lines[0]}
    name = next(line[len("event: ") :] for line in lines if line.startswith("event: "))
    data = next(line[len("data: ") :] for line in lines if line.startswith("data: "))
    return {"event": name, "data": json.loads(data)}


async def test_hello_then_meeting_and_section_events(base_url):
    u2 = await signed_in(base_url, "u2")
    u3 = await signed_in(base_url, "u3")
    try:
        async with u3.stream("GET", "/api/teams/team_lead/events") as response:
            assert response.status_code == 200
            assert response.headers["content-type"].startswith("text/event-stream")
            assert response.headers["cache-control"] == "no-cache, no-transform"
            stream = Stream(response)

            retry = await stream.block()
            assert retry["event"] == "retry"
            hello = await stream.block()
            assert hello["event"] == "hello"
            assert hello["data"]["meeting"] is None

            assert (await u2.post("/api/teams/team_lead/meetings")).status_code == 201
            meeting_event = await stream.until("meeting")
            assert meeting_event["data"]["meeting"]["section"] == "scorecard"
            meeting_id = meeting_event["data"]["meeting"]["id"]

            advanced = await u2.post(f"/api/teams/team_lead/meetings/{meeting_id}/advance")
            assert advanced.status_code == 200
            ids_event = await stream.until("meeting")
            assert ids_event["data"]["meeting"]["section"] == "ids"
    finally:
        await u2.aclose()
        await u3.aclose()


async def test_a_late_joiner_is_handed_the_running_meeting(base_url):
    u2 = await signed_in(base_url, "u2")
    u3 = await signed_in(base_url, "u3")
    try:
        meeting = (await u2.post("/api/teams/team_lead/meetings")).json()
        await u2.post(f"/api/teams/team_lead/meetings/{meeting['id']}/advance")

        async with u3.stream("GET", "/api/teams/team_lead/events") as response:
            stream = Stream(response)
            assert (await stream.block())["event"] == "retry"
            hello = await stream.block()
            assert hello["event"] == "hello"
            assert hello["data"]["meeting"]["id"] == meeting["id"]
            assert hello["data"]["meeting"]["section"] == "ids"
    finally:
        await u2.aclose()
        await u3.aclose()


async def test_an_idle_stream_gets_heartbeat_comments(base_url, monkeypatch):
    monkeypatch.setattr(broker_module, "HEARTBEAT_SECONDS", 0.2)
    u3 = await signed_in(base_url, "u3")
    try:
        async with u3.stream("GET", "/api/teams/team_lead/events") as response:
            stream = Stream(response)
            await stream.block()  # retry
            await stream.block()  # hello
            ping = await stream.block()
            assert ping == {"event": "comment", "data": ": ping"}
    finally:
        await u3.aclose()


async def test_open_streams_do_not_hold_database_connections(base_url):
    u3 = await signed_in(base_url, "u3")
    contexts = []
    try:
        # More streams than the pool's 15 connections. Each one must release its connection.
        for _ in range(20):
            context = u3.stream("GET", "/api/teams/team_lead/events")
            response = await context.__aenter__()
            contexts.append(context)
            assert response.status_code == 200
            stream = Stream(response)
            assert (await stream.block())["event"] == "retry"
            assert (await stream.block())["event"] == "hello"

        async def answers() -> int:
            return (await u3.get("/api/teams/team_lead/meetings/active")).status_code

        assert await asyncio.wait_for(answers(), WAIT) == 200
    finally:
        for context in contexts:
            await context.__aexit__(None, None, None)
        await u3.aclose()


async def test_authorization_is_checked_before_streaming(base_url):
    anonymous = httpx.AsyncClient(base_url=base_url, timeout=httpx.Timeout(10))
    u6 = await signed_in(base_url, "u6")
    try:
        response = await anonymous.get("/api/teams/team_lead/events")
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "unauthenticated"

        response = await u6.get("/api/teams/team_lead/events")
        assert response.status_code == 403
        assert response.headers["content-type"].startswith("application/json")
    finally:
        await anonymous.aclose()
        await u6.aclose()


async def test_closed_streams_leave_no_subscriptions_behind(app, base_url):
    broker = app.state.broker
    u3 = await signed_in(base_url, "u3")
    try:
        for _ in range(3):
            async with u3.stream("GET", "/api/teams/team_lead/events") as response:
                stream = Stream(response)
                assert (await stream.block())["event"] == "retry"
                assert (await stream.block())["event"] == "hello"
                assert broker.subscriber_count("team_lead") >= 1

        # Unsubscribing happens when the server notices the disconnect: poll for up to WAIT.
        for _ in range(int(WAIT / 0.02)):
            if broker.subscriber_count("team_lead") == 0:
                break
            await asyncio.sleep(0.02)
        assert broker.subscriber_count("team_lead") == 0
    finally:
        await u3.aclose()


async def test_stream_headers_stop_proxies_from_buffering(base_url):
    # Without no-transform the Next.js dev proxy gzips the stream and holds every event back.
    u3 = await signed_in(base_url, "u3")
    try:
        async with u3.stream("GET", "/api/teams/team_lead/events") as response:
            assert response.headers["content-type"].startswith("text/event-stream")
            assert response.headers["cache-control"] == "no-cache, no-transform"
            assert response.headers["x-accel-buffering"] == "no"
    finally:
        await u3.aclose()
