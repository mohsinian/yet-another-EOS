"""Shared fixtures.

Postgres is opt-in: a test only touches a database when it asks for `session` (raw SQL) or
`client` (the API), so the pure tests run without one.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import subprocess
import sys
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime
from pathlib import Path

import asyncpg
import httpx
import pytest
from asgi_lifespan import LifespanManager
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.clock import FixedClock
from app.config import Settings
from app.db import make_engine, make_sessionmaker
from app.main import create_app
from app.seed import apply_seed, read_seed

API_DIR = Path(__file__).resolve().parent.parent

# Postgres as the compose stack publishes it; the default test database lives there.
LOCAL_POSTGRES = "postgresql+asyncpg://eos:eos@localhost:55432"


@pytest.fixture(scope="session")
def test_database_url() -> str:
    """The database every DB test uses.

    TEST_DATABASE_URL overrides the default, which is unique per checkout (a hash of the
    api/ directory), so parallel checkouts never share a test database.
    """
    if os.environ.get("TEST_DATABASE_URL"):
        return os.environ["TEST_DATABASE_URL"]
    checkout_id = hashlib.sha1(str(API_DIR).encode()).hexdigest()[:8]
    return f"{LOCAL_POSTGRES}/eos_test_{checkout_id}"


@pytest.fixture(scope="session")
def migrated_database(test_database_url: str) -> Iterator[str]:
    """Drop and recreate the test database, migrate it to head, and yield its URL.

    Every run starts from an empty database, so it is recreated exactly like production.
    The database TEST_DATABASE_URL names is wiped on every run: never point it at one
    that holds anything you want to keep.
    """
    url = make_url(test_database_url)
    if not url.database:
        raise pytest.UsageError("TEST_DATABASE_URL must include a database name")
    # DROP DATABASE cannot be run from inside the database being dropped: use the
    # maintenance database `postgres`. WITH (FORCE) also evicts connections a previous
    # run may have left open.
    admin_dsn = (
        url.set(database="postgres")
        .render_as_string(hide_password=False)
        .replace("+asyncpg", "", 1)
    )
    escaped_name = url.database.replace('"', '""')

    async def recreate() -> None:
        admin = await asyncpg.connect(admin_dsn)
        try:
            await admin.execute(f'DROP DATABASE IF EXISTS "{escaped_name}" WITH (FORCE)')
            await admin.execute(f'CREATE DATABASE "{escaped_name}"')
        finally:
            await admin.close()

    asyncio.run(recreate())
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=API_DIR,
        env={**os.environ, "DATABASE_URL": test_database_url},
        check=True,
    )
    yield test_database_url


@pytest.fixture
async def engine(migrated_database: str) -> AsyncIterator[AsyncEngine]:
    """A new engine on the seeded test database. One per test: async engines must never
    outlive the event loop they were created in."""
    engine = make_engine(migrated_database)
    try:
        async with make_sessionmaker(engine)() as session:
            await apply_seed(session, read_seed(), reset=True)
            await session.execute(text("DELETE FROM app_clock"))
            await session.commit()
        yield engine
    finally:
        await engine.dispose()


@pytest.fixture
async def session(engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """A session on the seeded test database; whatever a test writes is discarded at the end."""
    async with make_sessionmaker(engine)() as session:
        yield session


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(datetime(2026, 11, 11, 15, 0, tzinfo=UTC))


@pytest.fixture
async def app(
    migrated_database: str, engine: AsyncEngine, clock: FixedClock
) -> AsyncIterator[FastAPI]:
    """The API on the seeded test database, with its lifespan started as uvicorn would."""
    application = create_app(
        Settings(database_url=migrated_database, app_clock="fixed"), clock=clock
    )
    async with LifespanManager(application):
        yield application


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        yield client
