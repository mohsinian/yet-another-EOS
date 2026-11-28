"""Issue sources: Rocks and To-Dos can also be made into an Issue (spec 7a).

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-28 00:00:00.000000+00:00

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Hand-written SQL, one statement per op.execute() (asyncpg prepares every statement, so a
# single call cannot carry more than one command). app/models.py mirrors all of it except the
# CHECK constraint, which lives in the database only.
UPGRADE: tuple[str, ...] = (
    # Composite unique keys so an Issue can point at a Rock or To-Do of the same team
    # (the same pattern as uq_measurables_id_team behind fk_issues_source_measurable).
    "ALTER TABLE rocks ADD CONSTRAINT uq_rocks_id_team UNIQUE (id, team_id);",
    "ALTER TABLE todos ADD CONSTRAINT uq_todos_id_team UNIQUE (id, team_id);",
    "ALTER TABLE issues ADD COLUMN source_rock_id text, ADD COLUMN source_todo_id text;",
    """
    ALTER TABLE issues ADD CONSTRAINT fk_issues_source_rock FOREIGN KEY (source_rock_id, team_id)
        REFERENCES rocks (id, team_id);
    """,
    """
    ALTER TABLE issues ADD CONSTRAINT fk_issues_source_todo FOREIGN KEY (source_todo_id, team_id)
        REFERENCES todos (id, team_id);
    """,
    """
    ALTER TABLE issues ADD CONSTRAINT ck_issues_one_source CHECK (num_nonnulls(
        source_measurable_id, source_rock_id, source_todo_id) <= 1);
    """,
    """
    -- No duplicate open Issue made from the same Rock or To-Do (the "Make it an Issue"
    -- guarantee, as for uq_issues_open_measurable_week).
    CREATE UNIQUE INDEX uq_issues_open_rock ON issues (source_rock_id)
      WHERE solved_at IS NULL AND source_rock_id IS NOT NULL;
    """,
    """
    CREATE UNIQUE INDEX uq_issues_open_todo ON issues (source_todo_id)
      WHERE solved_at IS NULL AND source_todo_id IS NOT NULL;
    """,
)

# Everything UPGRADE changed, undone in reverse order.
DOWNGRADE: tuple[str, ...] = (
    "DROP INDEX uq_issues_open_todo;",
    "DROP INDEX uq_issues_open_rock;",
    "ALTER TABLE issues DROP CONSTRAINT ck_issues_one_source;",
    "ALTER TABLE issues DROP CONSTRAINT fk_issues_source_todo;",
    "ALTER TABLE issues DROP CONSTRAINT fk_issues_source_rock;",
    "ALTER TABLE issues DROP COLUMN source_rock_id, DROP COLUMN source_todo_id;",
    "ALTER TABLE todos DROP CONSTRAINT uq_todos_id_team;",
    "ALTER TABLE rocks DROP CONSTRAINT uq_rocks_id_team;",
)


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
