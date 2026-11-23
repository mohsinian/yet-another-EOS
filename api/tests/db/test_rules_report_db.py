"""The rules report computed from Postgres, and the frozen summaries of the seeded meetings."""

import json
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select, text

from app.cli import rules_report
from app.config import Settings
from app.domain.report import build_rules_report
from app.models import Meeting
from app.services.report_data import load_report_dataset

GOLDEN = Path(__file__).resolve().parents[1] / "golden" / "rules_report_2026-11-11.json"
APP_NOW = datetime(2026, 11, 11, 15, 0, tzinfo=UTC)


async def test_report_from_the_database_matches_the_hand_computed_answer(session):
    report = build_rules_report(await load_report_dataset(session), APP_NOW)
    assert report == json.loads(GOLDEN.read_text())


async def test_rules_report_command_uses_a_fresh_seed_and_leaves_data_untouched(
    engine, session, migrated_database
):
    # Change live data: solve i1 and delete a score
    await session.execute(
        text("UPDATE issues SET solved_at = :t, resolution_note = 'done' WHERE id = 'i1'"),
        {"t": APP_NOW},
    )
    await session.execute(
        text("DELETE FROM scores WHERE measurable_id = 'm1' AND week_start = '2026-11-02'")
    )
    await session.commit()

    report = await rules_report(Settings(database_url=migrated_database), APP_NOW, live=False)
    assert report == json.loads(GOLDEN.read_text())  # computed on a fresh seed

    # ...and the live changes are still there (the fresh seed was rolled back)
    solved_at = await session.scalar(text("SELECT solved_at FROM issues WHERE id = 'i1'"))
    assert solved_at is not None
    live = await rules_report(Settings(database_url=migrated_database), APP_NOW, live=True)
    assert "i1" not in live["teams"]["team_lead"]["issue_order"]


async def test_seeded_meetings_have_frozen_summaries(session):
    meetings = {m.id: m for m in await session.scalars(select(Meeting))}
    mt1, mt2 = meetings["mt1"].summary, meetings["mt2"].summary
    assert mt1["scorecard_week"] == "2026-10-19"
    assert {m["id"]: m["status"] for m in mt1["measurables"]} == {
        "m1": "on_track",
        "m2": "on_track",
        "m3": "on_track",
        "m4": "on_track",
        "m5": "off_track",
    }
    assert [i["id"] for i in mt1["issues_solved"]] == ["i7"]
    assert [t["id"] for t in mt1["todos_created"]] == ["t20"]
    assert [a["id"] for a in mt1["attendees"]] == ["u1", "u2", "u3", "u4", "u5"]
    assert mt1["rating"] == 8.0
    assert mt2["scorecard_week"] == "2026-10-26"
    assert mt2["rating"] == 8.3
    assert [i["id"] for i in mt2["issues_solved"]] == ["i6"]
    assert [t["id"] for t in mt2["todos_created"]] == ["t30"]
    assert mt2["facilitator"] == {"id": "u2", "name": "Blake Brooks"}
