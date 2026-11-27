"""Fixtures for pure (no database) tests: the seed file as a `ReportDataset`."""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from app.domain.report import MeetingFacts, ReportDataset, RockFacts, TeamFacts
from app.domain.rules import Goal, IssueFacts, MeasurableFacts, MilestoneFacts, TodoFacts

SEED_PATH = Path(__file__).resolve().parents[2] / "seed" / "seed.json"


def dataset_from_seed(raw: dict[str, Any]) -> ReportDataset:
    """Map seed.json onto the report's input types (the DB loader produces the same shape)."""
    teams = []
    for team in raw["teams"]:
        tid = team["id"]
        measurables = [
            MeasurableFacts(
                id=m["id"],
                goal=_goal(m["goal"]),
                scores={
                    date.fromisoformat(s["week_start"]): Decimal(s["value"])
                    for s in raw["scores"]
                    if s["measurable_id"] == m["id"]
                },
            )
            for m in raw["measurables"]
            if m["team_id"] == tid
        ]
        todos = [
            TodoFacts(
                id=t["id"],
                due_date=date.fromisoformat(t["due_date"]),
                done_at=_instant(t["done_at"]),
                created_at=_instant(t["created_at"]),
            )
            for t in raw["todos"]
            if t["team_id"] == tid
        ]
        rocks = [
            RockFacts(
                id=r["id"],
                quarter=r["quarter"],
                status=r["status"],
                milestones=[
                    MilestoneFacts(
                        id=ms["id"], due_date=date.fromisoformat(ms["due_date"]), done=ms["done"]
                    )
                    for ms in raw["milestones"]
                    if ms["rock_id"] == r["id"]
                ],
            )
            for r in raw["rocks"]
            if r["team_id"] == tid
        ]
        issues = [
            IssueFacts(
                id=i["id"],
                priority=i["priority"],
                created_at=_instant(i["created_at"]),
                solved_at=_instant(i["solved_at"]),
            )
            for i in raw["issues"]
            if i["team_id"] == tid
        ]
        meetings = [
            MeetingFacts(
                id=mt["id"],
                started_at=_instant(mt["started_at"]),
                ended_at=_instant(mt["ended_at"]),
                attendee_ids=list(mt["attendee_ids"]),
                ratings=[r["rating"] for r in mt["ratings"]],
            )
            for mt in raw["meetings"]
            if mt["team_id"] == tid
        ]
        teams.append(TeamFacts(tid, measurables, todos, rocks, issues, meetings))
    return ReportDataset(timezone=raw["company"]["timezone"], teams=teams)


@pytest.fixture(scope="session")
def seed_raw() -> dict[str, Any]:
    # parse_float=Decimal keeps 3.0 and 2.1 exact (no binary float on the way in)
    return json.loads(SEED_PATH.read_text(), parse_float=Decimal)


@pytest.fixture(scope="session")
def seed_dataset(seed_raw: dict[str, Any]) -> ReportDataset:
    return dataset_from_seed(seed_raw)


def _goal(raw: dict[str, Any]) -> Goal:
    if raw["type"] == "between":
        return Goal(type="between", min=Decimal(raw["min"]), max=Decimal(raw["max"]))
    return Goal(type=raw["type"], value=Decimal(raw["value"]))


def _instant(value: str | None) -> datetime | None:
    return None if value is None else datetime.fromisoformat(value)
