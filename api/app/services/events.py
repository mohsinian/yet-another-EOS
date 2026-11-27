"""Team events: how a change in one browser reaches every other browser on the same team.

A service that changes team data calls `publish_invalidate` or `publish_meeting` *inside its
transaction*. That runs Postgres `pg_notify`, and Postgres delivers a notification only when the
transaction commits, so a change that is rolled back never produces an event.

Each API process LISTENs on `CHANNEL` (`app/realtime/broker.py`) and forwards the events to the
browsers subscribed to that team over Server-Sent Events.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

CHANNEL = "team_events"

# What a browser should refetch. Each name matches a group of GET endpoints.
Resource = Literal["scorecard", "issues", "todos", "rocks"]
RESOURCES: tuple[Resource, ...] = ("scorecard", "issues", "todos", "rocks")


@dataclass(frozen=True, slots=True)
class TeamEvent:
    """One notification on CHANNEL.

    - type "invalidate": data changed; `resources` says which lists to refetch.
    - type "meeting": the meeting `meeting_id` changed (started, joined, advanced, rated, ended).
    """

    team_id: str
    type: Literal["invalidate", "meeting"]
    resources: tuple[Resource, ...] = ()
    meeting_id: str | None = None

    def to_json(self) -> str:
        if self.type == "invalidate":
            body = {"team_id": self.team_id, "type": self.type, "resources": list(self.resources)}
        else:
            body = {"team_id": self.team_id, "type": self.type, "meeting_id": self.meeting_id}
        return json.dumps(body, separators=(",", ":"))

    @classmethod
    def from_json(cls, raw: str) -> TeamEvent | None:
        """Parse a notification payload; None for anything malformed (it is then ignored)."""
        try:
            body = json.loads(raw)
            team_id, kind = body["team_id"], body["type"]
            if not isinstance(team_id, str):
                return None
            if kind == "invalidate":
                resources = tuple(r for r in body["resources"] if r in RESOURCES)
                return cls(team_id=team_id, type="invalidate", resources=resources)
            if kind == "meeting" and isinstance(body["meeting_id"], str):
                return cls(team_id=team_id, type="meeting", meeting_id=body["meeting_id"])
        except (ValueError, KeyError, TypeError):
            return None
        return None


async def publish(session: AsyncSession, event: TeamEvent) -> None:
    """Queue `event`; Postgres sends it when the session's transaction commits."""
    await session.execute(
        text("SELECT pg_notify(:channel, :payload)"),
        {"channel": CHANNEL, "payload": event.to_json()},
    )


async def publish_invalidate(session: AsyncSession, team_id: str, *resources: Resource) -> None:
    """Tell the team's browsers to refetch these resources (after the commit)."""
    ordered = tuple(r for r in RESOURCES if r in resources)
    await publish(session, TeamEvent(team_id=team_id, type="invalidate", resources=ordered))


async def publish_meeting(session: AsyncSession, team_id: str, meeting_id: str) -> None:
    """Tell the team's browsers that this meeting's state changed (after the commit)."""
    await publish(session, TeamEvent(team_id=team_id, type="meeting", meeting_id=meeting_id))
