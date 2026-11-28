"""Audit trail: one append-only row per change to a team's data (spec 7b).

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-28 00:00:00.000000+00:00

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Hand-written SQL, one statement per op.execute() (asyncpg prepares every statement, so a
# single call cannot carry more than one command). app/models.py mirrors all of it except
# the CHECK constraints and the append-only trigger, which live in the database only.
UPGRADE: tuple[str, ...] = (
    """
    CREATE TABLE audit_events (
      id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
      team_id     text NOT NULL REFERENCES teams(id),
      actor_id    text NOT NULL REFERENCES users(id),
      at          timestamptz NOT NULL,
      action      text NOT NULL CHECK (action ~ '^[a-z]+\\.[a-z_]+$'),
      target_type text NOT NULL CHECK (target_type IN ('score', 'issue', 'todo', 'meeting')),
      target_id   text NOT NULL CHECK (btrim(target_id) <> ''),
      details     jsonb NOT NULL DEFAULT '{}'::jsonb
    );
    """,
    # Newest first for the Activity page: the index matches the reader's ORDER BY (team, id DESC).
    "CREATE INDEX ix_audit_events_team_id ON audit_events (team_id, id DESC);",
    # Append-only: rows can be added, never changed or deleted (TRUNCATE, used by `make reset`,
    # still works: it fires no row-level DELETE trigger).
    """
    CREATE FUNCTION trg_audit_events_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN RAISE EXCEPTION 'audit_events is append-only'; END $$;
    """,
    """
    CREATE TRIGGER audit_events_append_only BEFORE UPDATE OR DELETE ON audit_events
      FOR EACH ROW EXECUTE FUNCTION trg_audit_events_append_only();
    """,
)

# Everything UPGRADE created, dropped in reverse order.
DOWNGRADE: tuple[str, ...] = (
    "DROP TRIGGER audit_events_append_only ON audit_events;",
    "DROP FUNCTION trg_audit_events_append_only();",
    "DROP INDEX ix_audit_events_team_id;",
    "DROP TABLE audit_events;",
)


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
