"""Seed loader: `python -m app.seed [--reset] [--path PATH]` (run from api/).

It loads seed.json into an empty database and leaves a database that already has data
alone, so it is safe to run on every start. `--reset` empties the domain tables first.

All output goes to stderr: stdout stays clean for commands that print JSON.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator
from sqlalchemy import Table, delete, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db import make_engine, make_sessionmaker
from app.models import AppClock, Base
from app.services.meeting_summary import freeze_missing_summaries

Role = Literal["admin", "team_member", "observer"]
GoalType = Literal["at_least", "at_most", "between", "exactly"]
RockStatus = Literal["on_track", "off_track", "complete"]

# Seed tables in foreign-key order: parents before children.
INSERT_ORDER: tuple[str, ...] = (
    "companies",
    "teams",
    "users",
    "memberships",
    "measurables",
    "scores",
    "rocks",
    "milestones",
    "issues",
    "todos",
    "meetings",
    "meeting_attendees",
    "meeting_ratings",
)

# (table, sequence, id prefix): a new row's id is "<prefix><nextval>", e.g. i10, t42, mt3.
ID_SEQUENCES: tuple[tuple[str, str, str], ...] = (
    ("issues", "issues_id_seq", "i"),
    ("todos", "todos_id_seq", "t"),
    ("meetings", "meetings_id_seq", "mt"),
)

# Every table except app_clock, which stores no domain data.
DOMAIN_TABLES: tuple[str, ...] = tuple(
    table.name for table in Base.metadata.sorted_tables if table.name != "app_clock"
)


class _Record(BaseModel):
    """A seed record. Keys that are not expected are mistakes, so they fail fast."""

    model_config = ConfigDict(extra="forbid")


class CompanySeed(_Record):
    id: str
    name: str
    timezone: str

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"unknown IANA time zone {value!r}") from exc
        return value


class TeamSeed(_Record):
    id: str
    name: str


class UserSeed(_Record):
    id: str
    name: str
    email: str
    role: Role


class MembershipSeed(_Record):
    team_id: str
    user_id: str


class GoalSeed(_Record):
    type: GoalType
    value: Decimal | None = None
    min: Decimal | None = None
    max: Decimal | None = None


class MeasurableSeed(_Record):
    id: str
    team_id: str
    name: str
    owner_id: str
    unit: str
    goal: GoalSeed


class ScoreSeed(_Record):
    measurable_id: str
    week_start: date
    value: Decimal


class RockSeed(_Record):
    id: str
    team_id: str
    title: str
    owner_id: str
    quarter: str
    status: RockStatus


class MilestoneSeed(_Record):
    id: str
    rock_id: str
    title: str
    due_date: date
    done: bool


class IssueSourceSeed(_Record):
    measurable_id: str
    week_start: date


class IssueSeed(_Record):
    id: str
    team_id: str
    title: str
    owner_id: str
    priority: int | None = None
    created_at: datetime
    solved_at: datetime | None = None
    resolution_note: str | None = None
    source: IssueSourceSeed | None = None


class TodoSeed(_Record):
    id: str
    team_id: str
    title: str
    owner_id: str
    due_date: date
    done_at: datetime | None = None
    source_issue_id: str | None = None
    created_at: datetime


class RatingSeed(_Record):
    user_id: str
    rating: int


class MeetingSeed(_Record):
    id: str
    team_id: str
    facilitator_id: str
    started_at: datetime
    ended_at: datetime | None = None
    attendee_ids: list[str] = []
    ratings: list[RatingSeed] = []


class SeedData(_Record):
    """The parsed seed file. `meta` is documentation only and is never loaded."""

    meta: dict[str, Any] | None = None
    company: CompanySeed
    teams: list[TeamSeed]
    users: list[UserSeed]
    memberships: list[MembershipSeed]
    measurables: list[MeasurableSeed]
    scores: list[ScoreSeed]
    rocks: list[RockSeed]
    milestones: list[MilestoneSeed]
    issues: list[IssueSeed]
    todos: list[TodoSeed]
    meetings: list[MeetingSeed]


def read_seed(path: Path | None = None) -> SeedData:
    """Parse and validate seed.json (default: Settings().seed_path)."""
    path = path or Settings().seed_path
    # parse_float=Decimal keeps numbers exact: JSON 3.0 becomes Decimal("3.0"), never a float.
    data = json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)
    try:
        return SeedData.model_validate(data)
    except ValidationError as exc:
        raise ValueError(f"invalid seed file {path}:\n{exc}") from exc


async def truncate_all(session: AsyncSession) -> None:
    """Empty every domain table and restart the id sequences (next id: i1, t1, mt1).

    Does not commit: the caller owns the transaction.
    """
    await session.execute(text(f"TRUNCATE {', '.join(DOMAIN_TABLES)} RESTART IDENTITY CASCADE"))
    # RESTART IDENTITY only restarts sequences owned by a table column; these three are not.
    for _table, sequence, _prefix in ID_SEQUENCES:
        await session.execute(text(f"ALTER SEQUENCE {sequence} RESTART"))


async def apply_seed(
    session: AsyncSession, seed: SeedData, *, reset: bool = False
) -> dict[str, int]:
    """Load the seed into an empty database; returns the rows inserted per table.

    A database that already has data is left alone (every count 0). The API runs this on
    every start, and putting back a seeded row a user has since deleted (clearing a score
    deletes its row) would quietly undo their change.
    `reset=True` empties the domain tables first (`truncate_all`) and always loads.
    Afterwards each id sequence continues after the seeded ids, so new rows never reuse one.
    Does not commit: the caller owns the transaction.
    """
    if reset:
        await truncate_all(session)
    elif await _has_data(session):
        return dict.fromkeys(INSERT_ORDER, 0)
    rows = _rows(seed)
    inserted = {
        table: await _insert_missing(session, Base.metadata.tables[table], rows[table])
        for table in INSERT_ORDER
    }
    for table, sequence, prefix in ID_SEQUENCES:
        await session.execute(
            text(
                # Next value = max(largest "<prefix><n>" id + 1, where the sequence was heading).
                f"SELECT setval('{sequence}', GREATEST("
                f"COALESCE((SELECT MAX(substring(id FROM {len(prefix) + 1})::integer) "
                f"FROM {table} WHERE id ~ :pattern), 0) + 1, "
                f"CASE WHEN is_called THEN last_value + 1 ELSE last_value END), false) "
                f"FROM {sequence}"
            ),
            {"pattern": f"^{prefix}[0-9]+$"},
        )
    # Seeded meetings have already ended: store their summaries the same way a live meeting
    # does when it ends, so later edits can't change them.
    await freeze_missing_summaries(session)
    return inserted


async def _has_data(session: AsyncSession) -> bool:
    """True once the database holds a company: it was seeded before (and may be in use)."""
    return bool(await session.scalar(text("SELECT EXISTS (SELECT 1 FROM companies)")))


def _rows(seed: SeedData) -> dict[str, list[dict[str, Any]]]:
    """Seed records as column-name dicts, keyed by table name."""
    company_id = seed.company.id
    return {
        "companies": [
            {"id": seed.company.id, "name": seed.company.name, "timezone": seed.company.timezone}
        ],
        "teams": [{"id": t.id, "company_id": company_id, "name": t.name} for t in seed.teams],
        "users": [
            {"id": u.id, "company_id": company_id, "name": u.name, "email": u.email, "role": u.role}
            for u in seed.users
        ],
        "memberships": [{"team_id": m.team_id, "user_id": m.user_id} for m in seed.memberships],
        "measurables": [
            {
                "id": m.id,
                "team_id": m.team_id,
                "name": m.name,
                "owner_id": m.owner_id,
                "unit": m.unit,
                "goal_type": m.goal.type,
                "goal_value": m.goal.value,
                "goal_min": m.goal.min,
                "goal_max": m.goal.max,
                "sort_order": sort_order,
            }
            for sort_order, m in enumerate(seed.measurables)
        ],
        "scores": [
            {
                "measurable_id": s.measurable_id,
                "week_start": s.week_start,
                "value": s.value,
                "version": 1,
            }
            for s in seed.scores
        ],
        "rocks": [
            {
                "id": r.id,
                "team_id": r.team_id,
                "title": r.title,
                "owner_id": r.owner_id,
                "quarter": r.quarter,
                "status": r.status,
            }
            for r in seed.rocks
        ],
        "milestones": [
            {
                "id": m.id,
                "rock_id": m.rock_id,
                "title": m.title,
                "due_date": m.due_date,
                "done": m.done,
            }
            for m in seed.milestones
        ],
        "issues": [
            {
                "id": i.id,
                "team_id": i.team_id,
                "title": i.title,
                "owner_id": i.owner_id,
                "priority": i.priority,
                "created_at": i.created_at,
                "solved_at": i.solved_at,
                "resolution_note": i.resolution_note,
                "source_measurable_id": i.source.measurable_id if i.source else None,
                "source_week_start": i.source.week_start if i.source else None,
                "version": 1,
            }
            for i in seed.issues
        ],
        "todos": [
            {
                "id": t.id,
                "team_id": t.team_id,
                "title": t.title,
                "owner_id": t.owner_id,
                "due_date": t.due_date,
                "done_at": t.done_at,
                "source_issue_id": t.source_issue_id,
                "created_at": t.created_at,
            }
            for t in seed.todos
        ],
        "meetings": [
            # A seeded meeting is already over: apply_seed freezes its summary after loading.
            {
                "id": m.id,
                "team_id": m.team_id,
                "facilitator_id": m.facilitator_id,
                "started_at": m.started_at,
                "ended_at": m.ended_at,
                "current_section": "conclude",
                "section_started_at": m.started_at,
                "summary": None,
            }
            for m in seed.meetings
        ],
        "meeting_attendees": [
            {"meeting_id": m.id, "user_id": user_id, "joined_at": m.started_at}
            for m in seed.meetings
            for user_id in m.attendee_ids
        ],
        "meeting_ratings": [
            {"meeting_id": m.id, "user_id": r.user_id, "rating": r.rating, "rated_at": m.ended_at}
            for m in seed.meetings
            for r in m.ratings
        ],
    }


async def _insert_missing(
    session: AsyncSession, table: Table, rows: Sequence[dict[str, Any]]
) -> int:
    """One `INSERT ... ON CONFLICT (primary key) DO NOTHING` for all rows; how many were new."""
    if not rows:
        return 0
    primary_key = list(table.primary_key.columns)
    result = await session.execute(
        insert(table)
        .values(list(rows))
        .on_conflict_do_nothing(index_elements=primary_key)
        .returning(*primary_key)
    )
    return len(result.all())


async def _load(path: Path | None, reset: bool) -> dict[str, int]:
    engine = make_engine(Settings().database_url)
    try:
        async with make_sessionmaker(engine)() as session:
            inserted = await apply_seed(session, read_seed(path), reset=reset)
            if reset:
                # A restart then starts a fresh clock anchor at APP_NOW.
                await session.execute(delete(AppClock))
            await session.commit()
    finally:
        await engine.dispose()
    return inserted


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.seed",
        description="Load seed.json into an empty database; a database with data is left alone.",
    )
    parser.add_argument("--reset", action="store_true", help="empty every domain table first")
    parser.add_argument(
        "--path", type=Path, default=None, help="seed file (default: the SEED_PATH setting)"
    )
    args = parser.parse_args(argv)
    try:
        inserted = asyncio.run(_load(args.path, args.reset))
    except (OSError, SQLAlchemyError, ValueError) as exc:
        print(f"seed: failed: {exc}", file=sys.stderr)
        return 1
    if not args.reset and sum(inserted.values()) == 0:
        print(
            "seed: the database already has data; left it alone (--reset reloads)", file=sys.stderr
        )
        return 0
    per_table = ", ".join(f"{table} {count}" for table, count in inserted.items())
    print(f"seed: inserted {sum(inserted.values())} rows ({per_table})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
