"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-11-23 22:45:49.762801+00:00

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Hand-written SQL, one statement per op.execute() (asyncpg prepares every statement, so a
# single call cannot carry more than one command), in this order.
# app/models.py mirrors these tables; CHECK constraints and triggers live here only.
UPGRADE: tuple[str, ...] = (
    """
    CREATE TABLE companies (
      id        text PRIMARY KEY,
      name      text NOT NULL CHECK (btrim(name) <> ''),
      timezone  text NOT NULL CHECK (btrim(timezone) <> '')
    );
    """,
    """
    CREATE TABLE teams (
      id          text PRIMARY KEY,
      company_id  text NOT NULL REFERENCES companies(id),
      name        text NOT NULL CHECK (btrim(name) <> ''),
      UNIQUE (company_id, name)
    );
    """,
    """
    CREATE TABLE users (
      id          text PRIMARY KEY,
      company_id  text NOT NULL REFERENCES companies(id),
      name        text NOT NULL CHECK (btrim(name) <> ''),
      email       text NOT NULL UNIQUE CHECK (email = lower(email) AND position('@' IN email) > 1),
      role        text NOT NULL CHECK (role IN ('admin', 'team_member', 'observer'))
    );
    """,
    """
    CREATE TABLE memberships (
      team_id  text NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
      user_id  text NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      PRIMARY KEY (team_id, user_id)
    );
    """,
    "CREATE INDEX ix_memberships_user_id ON memberships (user_id);",
    """
    CREATE TABLE measurables (
      id          text PRIMARY KEY,
      team_id     text NOT NULL REFERENCES teams(id),
      name        text NOT NULL CHECK (btrim(name) <> ''),
      owner_id    text NOT NULL REFERENCES users(id),
      unit        text NOT NULL,
      goal_type   text NOT NULL CHECK (goal_type IN ('at_least', 'at_most', 'between', 'exactly')),
      goal_value  numeric,
      goal_min    numeric,
      goal_max    numeric,
      sort_order  integer NOT NULL DEFAULT 0,
      CONSTRAINT uq_measurables_id_team UNIQUE (id, team_id),
      CONSTRAINT ck_measurables_goal_shape CHECK (
        (goal_type = 'between' AND goal_value IS NULL AND goal_min IS NOT NULL
           AND goal_max IS NOT NULL AND goal_min <= goal_max)
        OR (goal_type <> 'between' AND goal_value IS NOT NULL AND goal_min IS NULL AND goal_max IS
            NULL)
      ),
      CONSTRAINT ck_measurables_goal_finite CHECK (
        goal_value NOT IN ('NaN', 'Infinity', '-Infinity')
        AND goal_min NOT IN ('NaN', 'Infinity', '-Infinity')
        AND goal_max NOT IN ('NaN', 'Infinity', '-Infinity')
      )
    );
    """,
    "CREATE INDEX ix_measurables_team_id ON measurables (team_id);",
    """
    CREATE TABLE scores (
      measurable_id  text NOT NULL REFERENCES measurables(id),
      week_start     date NOT NULL,
      value          numeric NOT NULL,
      version        integer NOT NULL DEFAULT 1 CHECK (version >= 1),
      updated_at     timestamptz,
      updated_by     text REFERENCES users(id),
      PRIMARY KEY (measurable_id, week_start),
      CONSTRAINT ck_scores_week_start_monday CHECK (extract(isodow FROM week_start) = 1),
      CONSTRAINT ck_scores_value_finite CHECK (value NOT IN ('NaN', 'Infinity', '-Infinity'))
    );
    """,
    """
    CREATE TABLE rocks (
      id        text PRIMARY KEY,
      team_id   text NOT NULL REFERENCES teams(id),
      title     text NOT NULL CHECK (btrim(title) <> ''),
      owner_id  text NOT NULL REFERENCES users(id),
      quarter   text NOT NULL CHECK (quarter ~ '^[0-9]{4}-Q[1-4]$'),
      -- status is owner-set (seeded)
      status    text NOT NULL CHECK (status IN ('on_track', 'off_track', 'complete'))
    );
    """,
    "CREATE INDEX ix_rocks_team_quarter ON rocks (team_id, quarter);",
    """
    CREATE TABLE milestones (
      id        text PRIMARY KEY,
      rock_id   text NOT NULL REFERENCES rocks(id) ON DELETE CASCADE,
      title     text NOT NULL CHECK (btrim(title) <> ''),
      due_date  date NOT NULL,
      done      boolean NOT NULL DEFAULT false
    );
    """,
    "CREATE INDEX ix_milestones_rock_id ON milestones (rock_id);",
    "CREATE SEQUENCE issues_id_seq;",
    "CREATE SEQUENCE todos_id_seq;",
    "CREATE SEQUENCE meetings_id_seq;",
    """
    CREATE TABLE issues (
      id                    text PRIMARY KEY DEFAULT ('i' || nextval('issues_id_seq')),
      team_id               text NOT NULL REFERENCES teams(id),
      title                 text NOT NULL CHECK (btrim(title) <> '' AND char_length(title) <= 200),
      owner_id              text NOT NULL REFERENCES users(id),
      priority              smallint CHECK (priority BETWEEN 1 AND 5),
      created_at            timestamptz NOT NULL,
      solved_at             timestamptz,
      resolution_note       text CHECK (char_length(resolution_note) <= 2000),
      source_measurable_id  text,
      source_week_start     date,
      version               integer NOT NULL DEFAULT 1 CHECK (version >= 1),
      CONSTRAINT uq_issues_id_team UNIQUE (id, team_id),
      CONSTRAINT fk_issues_source_measurable FOREIGN KEY (source_measurable_id, team_id)
        REFERENCES measurables (id, team_id),
      CONSTRAINT ck_issues_source_pair CHECK ((source_measurable_id IS NULL) = (source_week_start IS
          NULL)),
      CONSTRAINT ck_issues_source_week_monday CHECK (source_week_start IS NULL OR extract(isodow
          FROM source_week_start) = 1),
      CONSTRAINT ck_issues_solved_has_note CHECK (
        (solved_at IS NULL AND resolution_note IS NULL)
        OR (solved_at IS NOT NULL AND resolution_note IS NOT NULL AND btrim(resolution_note) <> '')
      ),
      CONSTRAINT ck_issues_solved_after_created CHECK (solved_at IS NULL OR solved_at >= created_at)
    );
    """,
    """
    -- No duplicate open Issue for the same Measurable + week (the "Make it an Issue" guarantee).
    CREATE UNIQUE INDEX uq_issues_open_measurable_week ON issues (source_measurable_id,
        source_week_start)
      WHERE solved_at IS NULL AND source_measurable_id IS NOT NULL;
    """,
    "CREATE INDEX ix_issues_team_open ON issues (team_id) WHERE solved_at IS NULL;",
    """
    CREATE TABLE todos (
      id               text PRIMARY KEY DEFAULT ('t' || nextval('todos_id_seq')),
      team_id          text NOT NULL REFERENCES teams(id),
      title            text NOT NULL CHECK (btrim(title) <> '' AND char_length(title) <= 200),
      owner_id         text NOT NULL REFERENCES users(id),
      due_date         date NOT NULL,
      done_at          timestamptz,
      source_issue_id  text,
      created_at       timestamptz NOT NULL,
      CONSTRAINT fk_todos_source_issue FOREIGN KEY (source_issue_id, team_id) REFERENCES issues (id,
          team_id),
      CONSTRAINT ck_todos_done_after_created CHECK (done_at IS NULL OR done_at >= created_at)
    );
    """,
    "CREATE INDEX ix_todos_team_due ON todos (team_id, due_date);",
    """
    CREATE TABLE meetings (
      id                  text PRIMARY KEY DEFAULT ('mt' || nextval('meetings_id_seq')),
      team_id             text NOT NULL REFERENCES teams(id),
      facilitator_id      text NOT NULL REFERENCES users(id),
      started_at          timestamptz NOT NULL,
      ended_at            timestamptz,
      current_section     text NOT NULL CHECK (current_section IN ('scorecard', 'ids', 'conclude')),
      section_started_at  timestamptz NOT NULL,
      summary             jsonb,
      CONSTRAINT uq_meetings_id_team UNIQUE (id, team_id),
      CONSTRAINT ck_meetings_end_after_start CHECK (ended_at IS NULL OR ended_at >= started_at),
      CONSTRAINT ck_meetings_section_after_start CHECK (section_started_at >= started_at),
      CONSTRAINT ck_meetings_summary_only_when_ended CHECK (summary IS NULL OR ended_at IS NOT NULL)
    );
    """,
    """
    -- One active meeting per team.
    CREATE UNIQUE INDEX uq_meetings_one_active_per_team ON meetings (team_id) WHERE ended_at IS
        NULL;
    """,
    """
    CREATE TABLE meeting_attendees (
      meeting_id  text NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
      user_id     text NOT NULL REFERENCES users(id),
      joined_at   timestamptz NOT NULL,
      PRIMARY KEY (meeting_id, user_id)
    );
    """,
    """
    CREATE TABLE meeting_ratings (
      meeting_id  text NOT NULL,
      user_id     text NOT NULL,
      rating      smallint NOT NULL CHECK (rating BETWEEN 1 AND 10),
      rated_at    timestamptz NOT NULL,
      PRIMARY KEY (meeting_id, user_id),
      CONSTRAINT fk_meeting_ratings_attendee FOREIGN KEY (meeting_id, user_id)
        REFERENCES meeting_attendees (meeting_id, user_id) ON DELETE CASCADE
    );
    """,
    """
    CREATE TABLE app_clock (
      app_now      timestamptz PRIMARY KEY,
      real_anchor  timestamptz NOT NULL
    );
    """,
    """
    -- Role rules backstop (the API enforces these too). Admins count as members of every team.
    CREATE FUNCTION assert_team_user(p_user_id text, p_team_id text, p_what text, p_allow_observer
        boolean)
    RETURNS void LANGUAGE plpgsql AS $$
    DECLARE v_role text;
    BEGIN
      SELECT role INTO v_role FROM users WHERE id = p_user_id;
      IF v_role IS NULL THEN
        RETURN;  -- the foreign key reports a missing user
      END IF;
      IF v_role = 'observer' AND NOT p_allow_observer THEN
        RAISE EXCEPTION '% % is an observer', p_what, p_user_id USING ERRCODE = 'check_violation';
      END IF;
      IF v_role <> 'admin' AND NOT EXISTS (
           SELECT 1 FROM memberships WHERE team_id = p_team_id AND user_id = p_user_id) THEN
        RAISE EXCEPTION '% % is not a member of team %', p_what, p_user_id, p_team_id
          USING ERRCODE = 'check_violation';
      END IF;
    END $$;
    """,
    """
    CREATE FUNCTION trg_owner_can_own() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      PERFORM assert_team_user(NEW.owner_id, NEW.team_id, 'owner', false);
      RETURN NEW;
    END $$;
    """,
    """
    CREATE FUNCTION trg_facilitator_can_facilitate() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      PERFORM assert_team_user(NEW.facilitator_id, NEW.team_id, 'facilitator', false);
      RETURN NEW;
    END $$;
    """,
    """
    CREATE FUNCTION trg_attendee_can_join() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      PERFORM assert_team_user(NEW.user_id, (SELECT team_id FROM meetings WHERE id =
          NEW.meeting_id),
                               'attendee', true);
      RETURN NEW;
    END $$;
    """,
    """
    CREATE FUNCTION trg_rater_can_rate() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      PERFORM assert_team_user(NEW.user_id, (SELECT team_id FROM meetings WHERE id =
          NEW.meeting_id),
                               'rater', false);
      RETURN NEW;
    END $$;
    """,
    """
    CREATE TRIGGER measurables_owner BEFORE INSERT OR UPDATE OF owner_id, team_id ON measurables
      FOR EACH ROW EXECUTE FUNCTION trg_owner_can_own();
    """,
    """
    CREATE TRIGGER rocks_owner BEFORE INSERT OR UPDATE OF owner_id, team_id ON rocks
      FOR EACH ROW EXECUTE FUNCTION trg_owner_can_own();
    """,
    """
    CREATE TRIGGER issues_owner BEFORE INSERT OR UPDATE OF owner_id, team_id ON issues
      FOR EACH ROW EXECUTE FUNCTION trg_owner_can_own();
    """,
    """
    CREATE TRIGGER todos_owner BEFORE INSERT OR UPDATE OF owner_id, team_id ON todos
      FOR EACH ROW EXECUTE FUNCTION trg_owner_can_own();
    """,
    """
    CREATE TRIGGER meetings_facilitator BEFORE INSERT OR UPDATE OF facilitator_id, team_id ON
        meetings
      FOR EACH ROW EXECUTE FUNCTION trg_facilitator_can_facilitate();
    """,
    """
    CREATE TRIGGER meeting_attendees_member BEFORE INSERT OR UPDATE ON meeting_attendees
      FOR EACH ROW EXECUTE FUNCTION trg_attendee_can_join();
    """,
    """
    CREATE TRIGGER meeting_ratings_rater BEFORE INSERT OR UPDATE ON meeting_ratings
      FOR EACH ROW EXECUTE FUNCTION trg_rater_can_rate();
    """,
)

# Everything UPGRADE created, dropped in reverse order.
DOWNGRADE: tuple[str, ...] = (
    "DROP TRIGGER meeting_ratings_rater ON meeting_ratings;",
    "DROP TRIGGER meeting_attendees_member ON meeting_attendees;",
    "DROP TRIGGER meetings_facilitator ON meetings;",
    "DROP TRIGGER todos_owner ON todos;",
    "DROP TRIGGER issues_owner ON issues;",
    "DROP TRIGGER rocks_owner ON rocks;",
    "DROP TRIGGER measurables_owner ON measurables;",
    "DROP FUNCTION trg_rater_can_rate();",
    "DROP FUNCTION trg_attendee_can_join();",
    "DROP FUNCTION trg_facilitator_can_facilitate();",
    "DROP FUNCTION trg_owner_can_own();",
    "DROP FUNCTION assert_team_user(text, text, text, boolean);",
    "DROP TABLE app_clock;",
    "DROP TABLE meeting_ratings;",
    "DROP TABLE meeting_attendees;",
    "DROP TABLE meetings;",
    "DROP TABLE todos;",
    "DROP SEQUENCE todos_id_seq;",
    "DROP TABLE issues;",
    "DROP SEQUENCE issues_id_seq;",
    "DROP TABLE milestones;",
    "DROP TABLE rocks;",
    "DROP TABLE scores;",
    "DROP TABLE measurables;",
    "DROP TABLE memberships;",
    "DROP TABLE users;",
    "DROP TABLE teams;",
    "DROP TABLE companies;",
    "DROP SEQUENCE meetings_id_seq;",
)


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
