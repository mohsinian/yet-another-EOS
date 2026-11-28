"""SQLAlchemy models for every table.

The schema is owned by the Alembic migration, which is the source of truth; these models
mirror it (tables, columns, keys, unique constraints and indexes) so queries are typed.
CHECK constraints and triggers exist in the database only.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    timezone: Mapped[str] = mapped_column(Text)


class Team(Base):
    __tablename__ = "teams"
    __table_args__ = (UniqueConstraint("company_id", "name"),)

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    company_id: Mapped[str] = mapped_column(Text, ForeignKey("companies.id"))
    name: Mapped[str] = mapped_column(Text)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    company_id: Mapped[str] = mapped_column(Text, ForeignKey("companies.id"))
    name: Mapped[str] = mapped_column(Text)
    email: Mapped[str] = mapped_column(Text, unique=True)
    role: Mapped[str] = mapped_column(Text)


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (Index("ix_memberships_user_id", "user_id"),)

    team_id: Mapped[str] = mapped_column(
        Text, ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[str] = mapped_column(
        Text, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )


class Measurable(Base):
    __tablename__ = "measurables"
    __table_args__ = (
        UniqueConstraint("id", "team_id", name="uq_measurables_id_team"),
        Index("ix_measurables_team_id", "team_id"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    team_id: Mapped[str] = mapped_column(Text, ForeignKey("teams.id"))
    name: Mapped[str] = mapped_column(Text)
    owner_id: Mapped[str] = mapped_column(Text, ForeignKey("users.id"))
    unit: Mapped[str] = mapped_column(Text)
    goal_type: Mapped[str] = mapped_column(Text)
    goal_value: Mapped[Decimal | None] = mapped_column(Numeric)
    goal_min: Mapped[Decimal | None] = mapped_column(Numeric)
    goal_max: Mapped[Decimal | None] = mapped_column(Numeric)
    sort_order: Mapped[int] = mapped_column(Integer, server_default=text("0"))


class Score(Base):
    __tablename__ = "scores"

    measurable_id: Mapped[str] = mapped_column(Text, ForeignKey("measurables.id"), primary_key=True)
    week_start: Mapped[date] = mapped_column(Date, primary_key=True)
    value: Mapped[Decimal] = mapped_column(Numeric)
    version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_by: Mapped[str | None] = mapped_column(Text, ForeignKey("users.id"))


class Rock(Base):
    __tablename__ = "rocks"
    __table_args__ = (
        UniqueConstraint("id", "team_id", name="uq_rocks_id_team"),
        Index("ix_rocks_team_quarter", "team_id", "quarter"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    team_id: Mapped[str] = mapped_column(Text, ForeignKey("teams.id"))
    title: Mapped[str] = mapped_column(Text)
    owner_id: Mapped[str] = mapped_column(Text, ForeignKey("users.id"))
    quarter: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)


class Milestone(Base):
    __tablename__ = "milestones"
    __table_args__ = (Index("ix_milestones_rock_id", "rock_id"),)

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    rock_id: Mapped[str] = mapped_column(Text, ForeignKey("rocks.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(Text)
    due_date: Mapped[date] = mapped_column(Date)
    done: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))


class Issue(Base):
    __tablename__ = "issues"
    __table_args__ = (
        UniqueConstraint("id", "team_id", name="uq_issues_id_team"),
        ForeignKeyConstraint(
            ["source_measurable_id", "team_id"],
            ["measurables.id", "measurables.team_id"],
            name="fk_issues_source_measurable",
        ),
        ForeignKeyConstraint(
            ["source_rock_id", "team_id"],
            ["rocks.id", "rocks.team_id"],
            name="fk_issues_source_rock",
        ),
        ForeignKeyConstraint(
            ["source_todo_id", "team_id"],
            ["todos.id", "todos.team_id"],
            name="fk_issues_source_todo",
            # todos.source_issue_id -> issues closes a cycle between the two tables;
            # use_alter keeps SQLAlchemy's table sorting (used by the seed reset) warning-free.
            use_alter=True,
        ),
        Index(
            "uq_issues_open_measurable_week",
            "source_measurable_id",
            "source_week_start",
            unique=True,
            postgresql_where=text("solved_at IS NULL AND source_measurable_id IS NOT NULL"),
        ),
        Index(
            "uq_issues_open_rock",
            "source_rock_id",
            unique=True,
            postgresql_where=text("solved_at IS NULL AND source_rock_id IS NOT NULL"),
        ),
        Index(
            "uq_issues_open_todo",
            "source_todo_id",
            unique=True,
            postgresql_where=text("solved_at IS NULL AND source_todo_id IS NOT NULL"),
        ),
        Index("ix_issues_team_open", "team_id", postgresql_where=text("solved_at IS NULL")),
    )

    id: Mapped[str] = mapped_column(
        Text, primary_key=True, server_default=text("'i' || nextval('issues_id_seq')")
    )
    team_id: Mapped[str] = mapped_column(Text, ForeignKey("teams.id"))
    title: Mapped[str] = mapped_column(Text)
    owner_id: Mapped[str] = mapped_column(Text, ForeignKey("users.id"))
    priority: Mapped[int | None] = mapped_column(SmallInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    solved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_note: Mapped[str | None] = mapped_column(Text)
    source_measurable_id: Mapped[str | None] = mapped_column(Text)
    source_week_start: Mapped[date | None] = mapped_column(Date)
    source_rock_id: Mapped[str | None] = mapped_column(Text)
    source_todo_id: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, server_default=text("1"))


class Todo(Base):
    __tablename__ = "todos"
    __table_args__ = (
        UniqueConstraint("id", "team_id", name="uq_todos_id_team"),
        ForeignKeyConstraint(
            ["source_issue_id", "team_id"],
            ["issues.id", "issues.team_id"],
            name="fk_todos_source_issue",
        ),
        Index("ix_todos_team_due", "team_id", "due_date"),
    )

    id: Mapped[str] = mapped_column(
        Text, primary_key=True, server_default=text("'t' || nextval('todos_id_seq')")
    )
    team_id: Mapped[str] = mapped_column(Text, ForeignKey("teams.id"))
    title: Mapped[str] = mapped_column(Text)
    owner_id: Mapped[str] = mapped_column(Text, ForeignKey("users.id"))
    due_date: Mapped[date] = mapped_column(Date)
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_issue_id: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Meeting(Base):
    __tablename__ = "meetings"
    __table_args__ = (
        UniqueConstraint("id", "team_id", name="uq_meetings_id_team"),
        Index(
            "uq_meetings_one_active_per_team",
            "team_id",
            unique=True,
            postgresql_where=text("ended_at IS NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(
        Text, primary_key=True, server_default=text("'mt' || nextval('meetings_id_seq')")
    )
    team_id: Mapped[str] = mapped_column(Text, ForeignKey("teams.id"))
    facilitator_id: Mapped[str] = mapped_column(Text, ForeignKey("users.id"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    current_section: Mapped[str] = mapped_column(Text)
    section_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # none_as_null: Python None is stored as SQL NULL. By default SQLAlchemy stores it as the
    # JSON value `null`, which `summary IS NULL` (and the "only when ended" CHECK) would miss.
    summary: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))


class MeetingAttendee(Base):
    __tablename__ = "meeting_attendees"

    meeting_id: Mapped[str] = mapped_column(
        Text, ForeignKey("meetings.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[str] = mapped_column(Text, ForeignKey("users.id"), primary_key=True)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MeetingRating(Base):
    __tablename__ = "meeting_ratings"
    __table_args__ = (
        ForeignKeyConstraint(
            ["meeting_id", "user_id"],
            ["meeting_attendees.meeting_id", "meeting_attendees.user_id"],
            name="fk_meeting_ratings_attendee",
            ondelete="CASCADE",
        ),
    )

    meeting_id: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[str] = mapped_column(Text, primary_key=True)
    rating: Mapped[int] = mapped_column(SmallInteger)
    rated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AppClock(Base):
    __tablename__ = "app_clock"

    app_now: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    real_anchor: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AuditEvent(Base):
    """One recorded change to a team's data (spec 7b). Append-only in the database:
    a trigger refuses UPDATE and DELETE, so history is never rewritten."""

    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_events_team_id", "team_id", text("id DESC")),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    team_id: Mapped[str] = mapped_column(Text, ForeignKey("teams.id"))
    actor_id: Mapped[str] = mapped_column(Text, ForeignKey("users.id"))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    action: Mapped[str] = mapped_column(Text)
    target_type: Mapped[str] = mapped_column(Text)
    target_id: Mapped[str] = mapped_column(Text)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB)
