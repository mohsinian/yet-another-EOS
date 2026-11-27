# Spec 1a — Backend foundation (FastAPI + Postgres + Alembic + seed + Docker image)

> **You are the implementation worker, not the orchestrator.** Ignore the orchestrator/delegation rules in `CLAUDE.md`: never run `glm-worker` or `glm-fleet`, implement everything yourself. Do not commit, push or switch branches. Never run `docker compose down`, `docker rm`, `docker volume rm` or anything that stops/removes containers or volumes.

You are implementing the backend foundation for a Level 10 Meeting app (EOS-style: weekly Measurables/Scores, Rocks/Milestones, To-Dos, Issues, meetings). You cannot ask questions: where this spec is silent, choose the simplest conventional option and list it under "Deviations / choices" in your final report.

## Goal
A runnable FastAPI service in `api/` with: settings, an injectable clock, an async DB layer, SQLAlchemy models, one Alembic migration that creates the full schema below **exactly**, an idempotent seed loader for `api/seed/seed.json`, a health endpoint, a multi-stage Docker image, and a pytest setup with DB tests. No business rules and no auth yet.

## Scope
Create/modify only these paths (all under `api/`):
- `pyproject.toml`, `uv.lock`, `.python-version`, `alembic.ini`, `Dockerfile`, `.dockerignore`, `docker-entrypoint.sh`
- `alembic/env.py`, `alembic/script.py.mako`, `alembic/versions/0001_initial.py`
- `app/config.py`, `app/clock.py`, `app/db.py`, `app/models.py`, `app/seed.py`, `app/main.py`
- `app/api/__init__.py`, `app/api/router.py`, `app/api/routes/__init__.py`, `app/api/routes/health.py`, `app/schemas/__init__.py`, `app/schemas/meta.py`
- `tests/conftest.py`, `tests/db/test_constraints.py`, `tests/db/test_seed.py`, `tests/db/test_schema.py`, `tests/test_clock.py`, `tests/test_health.py`

**Do not create or modify**: `app/__init__.py`, anything in `app/domain/`, `tests/unit/`, `tests/golden/`, `api/openapi.json`, `api/seed/seed.json`, `app/cli.py`, and anything outside `api/` (`compose.yaml`, `Makefile`, `Caddyfile`, `web/`, `docs/`, `specs/`, `.claude/`, `CLAUDE.md`). Those belong to other people working in parallel. Do not implement auth, sessions or any route other than health.

## Context you must respect
- Read `../compose.yaml` and `../Makefile` (read-only) — your image and commands must work with them. The `api` service builds `./api` with `target: runtime`, sets `DATABASE_URL`, `APP_NOW`, `APP_CLOCK`, `SESSION_SECRET`, and health-checks `GET http://127.0.0.1:8000/api/health`. `make rules-report` will run `docker compose run --rm -T api python -m app.cli rules-report` and expects **only JSON on stdout** — so the entrypoint and seed must log to **stderr** only.
- A Postgres 16 server for development/tests is running in Docker at `127.0.0.1:55432`, user `eos`, password `eos`, database `eos` (superuser; may create databases). Do not stop, remove or recreate it, and never run `docker compose down`.
- Company time zone is `America/Chicago`; all timestamps are stored as `timestamptz` (UTC). **Never** use DB-side `now()`/`CURRENT_TIMESTAMP` defaults or `datetime.now()`/`datetime.utcnow()` for business timestamps — the only place allowed to read the real clock is `app/clock.py`.
- Seed ids (`u1`, `m1`, `t12`, `mt1`, …) must be kept exactly.

## Tech and versions
- Python **3.12** managed by **uv** (`uv init`-style project, `[tool.uv] package = false`; code runs from the `api/` directory, `app` is the top-level package).
- Runtime deps: `fastapi`, `uvicorn[standard]`, `sqlalchemy[asyncio]>=2.0`, `asyncpg`, `alembic`, `pydantic>=2`, `pydantic-settings`, `itsdangerous`, `sse-starlette`, `tzdata`. Dev deps (`[dependency-groups] dev`): `pytest`, `pytest-asyncio`, `httpx`, `asgi-lifespan`, `ruff`. Use current stable versions; commit `uv.lock`. **No other dependencies.**
- Ruff: `line-length = 100`, `target-version = "py312"`, lint `select = ["E", "F", "I", "UP", "B", "ASYNC"]`. Code must pass `ruff check` and `ruff format --check`.
- Pytest config in `pyproject.toml`: `testpaths = ["tests"]`, `pythonpath = ["."]`, `asyncio_mode = "auto"`, `asyncio_default_fixture_loop_scope = "function"`, `addopts = "-q --import-mode=importlib"`. No `__init__.py` files under `tests/`.

## 1. Settings — `app/config.py`
`class Settings(BaseSettings)` (pydantic-settings, env vars, case-insensitive) with:
| Field | Env | Default | Notes |
|---|---|---|---|
| `database_url: str` | `DATABASE_URL` | `postgresql+asyncpg://eos:eos@localhost:55432/eos` | |
| `app_now: datetime` | `APP_NOW` | `2026-11-11T15:00:00Z` | Validator: parse ISO-8601; must be timezone-aware (reject naive); convert to UTC. |
| `app_clock: Literal["anchored", "fixed"]` | `APP_CLOCK` | `anchored` | |
| `session_secret: str` | `SESSION_SECRET` | `dev-only-insecure-session-secret` | min length 16 |
| `cookie_secure: bool` | `COOKIE_SECURE` | `False` | |
| `seed_path: Path` | `SEED_PATH` | `<api dir>/seed/seed.json` | resolve relative to the `api/` directory, not the CWD |

Expose `get_settings()` decorated with `functools.lru_cache`.

## 2. Clock — `app/clock.py`
```python
class Clock(Protocol):
    def now(self) -> datetime: ...            # always timezone-aware UTC

class FixedClock:                              # tests and the rules report
    def __init__(self, at: datetime) -> None   # require aware; store as UTC
    def now(self) -> datetime
    def set(self, at: datetime) -> None
    def advance(self, **delta: float) -> None  # e.g. advance(minutes=6) -> += timedelta(**delta)

class AnchoredClock:                           # the running app: starts at APP_NOW and ticks in real time
    def __init__(self, app_now: datetime, real_anchor: datetime,
                 real_now: Callable[[], datetime] = real_utc_now) -> None
    def now(self) -> datetime                  # app_now + (real_now() - real_anchor)

def real_utc_now() -> datetime                 # the ONLY call to datetime.now(timezone.utc) in the codebase

async def load_anchored_clock(engine: AsyncEngine, app_now: datetime,
                              real_now: Callable[[], datetime] = real_utc_now) -> AnchoredClock
    # In one transaction:
    #   INSERT INTO app_clock (app_now, real_anchor) VALUES (:app_now, :real_now) ON CONFLICT (app_now) DO NOTHING
    #   SELECT real_anchor FROM app_clock WHERE app_now = :app_now
    # so restarts and multiple processes share one anchor; a different APP_NOW starts a new anchor.

def get_clock(request: Request) -> Clock       # FastAPI dependency: returns request.app.state.clock
```

## 3. Database layer — `app/db.py`
- `def make_engine(url: str) -> AsyncEngine` (`create_async_engine(url, pool_pre_ping=True)`).
- `def make_sessionmaker(engine) -> async_sessionmaker[AsyncSession]` with `expire_on_commit=False`.
- `async def get_session(request: Request) -> AsyncIterator[AsyncSession]`: FastAPI dependency yielding a session from `request.app.state.sessionmaker`; it does **not** auto-commit (callers commit), and it closes the session at the end.

## 4. Schema — Alembic `0001_initial.py` + `app/models.py`
The migration's `upgrade()` creates **exactly** the schema below (execute it as SQL with `op.execute`, in this order). `downgrade()` drops everything it created (triggers, functions, tables, sequences) in reverse order. Alembic `env.py` must be async (asyncpg) and read the URL from `Settings().database_url` (env var `DATABASE_URL` overrides); revision id `0001`.

```sql
CREATE TABLE companies (
  id        text PRIMARY KEY,
  name      text NOT NULL CHECK (btrim(name) <> ''),
  timezone  text NOT NULL CHECK (btrim(timezone) <> '')
);

CREATE TABLE teams (
  id          text PRIMARY KEY,
  company_id  text NOT NULL REFERENCES companies(id),
  name        text NOT NULL CHECK (btrim(name) <> ''),
  UNIQUE (company_id, name)
);

CREATE TABLE users (
  id          text PRIMARY KEY,
  company_id  text NOT NULL REFERENCES companies(id),
  name        text NOT NULL CHECK (btrim(name) <> ''),
  email       text NOT NULL UNIQUE CHECK (email = lower(email) AND position('@' IN email) > 1),
  role        text NOT NULL CHECK (role IN ('admin', 'team_member', 'observer'))
);

CREATE TABLE memberships (
  team_id  text NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
  user_id  text NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  PRIMARY KEY (team_id, user_id)
);
CREATE INDEX ix_memberships_user_id ON memberships (user_id);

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
    OR (goal_type <> 'between' AND goal_value IS NOT NULL AND goal_min IS NULL AND goal_max IS NULL)
  ),
  CONSTRAINT ck_measurables_goal_finite CHECK (
    goal_value NOT IN ('NaN', 'Infinity', '-Infinity')
    AND goal_min NOT IN ('NaN', 'Infinity', '-Infinity')
    AND goal_max NOT IN ('NaN', 'Infinity', '-Infinity')
  )
);
CREATE INDEX ix_measurables_team_id ON measurables (team_id);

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

CREATE TABLE rocks (
  id        text PRIMARY KEY,
  team_id   text NOT NULL REFERENCES teams(id),
  title     text NOT NULL CHECK (btrim(title) <> ''),
  owner_id  text NOT NULL REFERENCES users(id),
  quarter   text NOT NULL CHECK (quarter ~ '^[0-9]{4}-Q[1-4]$'),
  status    text NOT NULL CHECK (status IN ('on_track', 'off_track', 'complete'))  -- owner-set (seeded) status
);
CREATE INDEX ix_rocks_team_quarter ON rocks (team_id, quarter);

CREATE TABLE milestones (
  id        text PRIMARY KEY,
  rock_id   text NOT NULL REFERENCES rocks(id) ON DELETE CASCADE,
  title     text NOT NULL CHECK (btrim(title) <> ''),
  due_date  date NOT NULL,
  done      boolean NOT NULL DEFAULT false
);
CREATE INDEX ix_milestones_rock_id ON milestones (rock_id);

CREATE SEQUENCE issues_id_seq;
CREATE SEQUENCE todos_id_seq;
CREATE SEQUENCE meetings_id_seq;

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
  CONSTRAINT ck_issues_source_pair CHECK ((source_measurable_id IS NULL) = (source_week_start IS NULL)),
  CONSTRAINT ck_issues_source_week_monday CHECK (source_week_start IS NULL OR extract(isodow FROM source_week_start) = 1),
  CONSTRAINT ck_issues_solved_has_note CHECK (
    (solved_at IS NULL AND resolution_note IS NULL)
    OR (solved_at IS NOT NULL AND resolution_note IS NOT NULL AND btrim(resolution_note) <> '')
  ),
  CONSTRAINT ck_issues_solved_after_created CHECK (solved_at IS NULL OR solved_at >= created_at)
);
-- No duplicate open Issue for the same Measurable + week (the "Make it an Issue" guarantee).
CREATE UNIQUE INDEX uq_issues_open_measurable_week ON issues (source_measurable_id, source_week_start)
  WHERE solved_at IS NULL AND source_measurable_id IS NOT NULL;
CREATE INDEX ix_issues_team_open ON issues (team_id) WHERE solved_at IS NULL;

CREATE TABLE todos (
  id               text PRIMARY KEY DEFAULT ('t' || nextval('todos_id_seq')),
  team_id          text NOT NULL REFERENCES teams(id),
  title            text NOT NULL CHECK (btrim(title) <> '' AND char_length(title) <= 200),
  owner_id         text NOT NULL REFERENCES users(id),
  due_date         date NOT NULL,
  done_at          timestamptz,
  source_issue_id  text,
  created_at       timestamptz NOT NULL,
  CONSTRAINT fk_todos_source_issue FOREIGN KEY (source_issue_id, team_id) REFERENCES issues (id, team_id),
  CONSTRAINT ck_todos_done_after_created CHECK (done_at IS NULL OR done_at >= created_at)
);
CREATE INDEX ix_todos_team_due ON todos (team_id, due_date);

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
-- One active meeting per team.
CREATE UNIQUE INDEX uq_meetings_one_active_per_team ON meetings (team_id) WHERE ended_at IS NULL;

CREATE TABLE meeting_attendees (
  meeting_id  text NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
  user_id     text NOT NULL REFERENCES users(id),
  joined_at   timestamptz NOT NULL,
  PRIMARY KEY (meeting_id, user_id)
);

CREATE TABLE meeting_ratings (
  meeting_id  text NOT NULL,
  user_id     text NOT NULL,
  rating      smallint NOT NULL CHECK (rating BETWEEN 1 AND 10),
  rated_at    timestamptz NOT NULL,
  PRIMARY KEY (meeting_id, user_id),
  CONSTRAINT fk_meeting_ratings_attendee FOREIGN KEY (meeting_id, user_id)
    REFERENCES meeting_attendees (meeting_id, user_id) ON DELETE CASCADE
);

CREATE TABLE app_clock (
  app_now      timestamptz PRIMARY KEY,
  real_anchor  timestamptz NOT NULL
);

-- Role rules backstop (the API enforces these too). Admins count as members of every team.
CREATE FUNCTION assert_team_user(p_user_id text, p_team_id text, p_what text, p_allow_observer boolean)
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

CREATE FUNCTION trg_owner_can_own() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  PERFORM assert_team_user(NEW.owner_id, NEW.team_id, 'owner', false);
  RETURN NEW;
END $$;

CREATE FUNCTION trg_facilitator_can_facilitate() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  PERFORM assert_team_user(NEW.facilitator_id, NEW.team_id, 'facilitator', false);
  RETURN NEW;
END $$;

CREATE FUNCTION trg_attendee_can_join() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  PERFORM assert_team_user(NEW.user_id, (SELECT team_id FROM meetings WHERE id = NEW.meeting_id),
                           'attendee', true);
  RETURN NEW;
END $$;

CREATE FUNCTION trg_rater_can_rate() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  PERFORM assert_team_user(NEW.user_id, (SELECT team_id FROM meetings WHERE id = NEW.meeting_id),
                           'rater', false);
  RETURN NEW;
END $$;

CREATE TRIGGER measurables_owner BEFORE INSERT OR UPDATE OF owner_id, team_id ON measurables
  FOR EACH ROW EXECUTE FUNCTION trg_owner_can_own();
CREATE TRIGGER rocks_owner BEFORE INSERT OR UPDATE OF owner_id, team_id ON rocks
  FOR EACH ROW EXECUTE FUNCTION trg_owner_can_own();
CREATE TRIGGER issues_owner BEFORE INSERT OR UPDATE OF owner_id, team_id ON issues
  FOR EACH ROW EXECUTE FUNCTION trg_owner_can_own();
CREATE TRIGGER todos_owner BEFORE INSERT OR UPDATE OF owner_id, team_id ON todos
  FOR EACH ROW EXECUTE FUNCTION trg_owner_can_own();
CREATE TRIGGER meetings_facilitator BEFORE INSERT OR UPDATE OF facilitator_id, team_id ON meetings
  FOR EACH ROW EXECUTE FUNCTION trg_facilitator_can_facilitate();
CREATE TRIGGER meeting_attendees_member BEFORE INSERT OR UPDATE ON meeting_attendees
  FOR EACH ROW EXECUTE FUNCTION trg_attendee_can_join();
CREATE TRIGGER meeting_ratings_rater BEFORE INSERT OR UPDATE ON meeting_ratings
  FOR EACH ROW EXECUTE FUNCTION trg_rater_can_rate();
```

`app/models.py`: SQLAlchemy 2.0 declarative models (`DeclarativeBase`, `Mapped[...]`, `mapped_column`) for every table above, with the same table names, column names, types (`Text`, `Numeric`, `Date`, `DateTime(timezone=True)`, `SmallInteger`, `Integer`, `Boolean`, `JSONB`), nullability, primary keys, foreign keys (including the composite ones), unique constraints and indexes (partial ones via `postgresql_where`). Numeric columns map to `decimal.Decimal`. Use `server_default` only for the id sequences, `version`, `done`, and `sort_order` defaults. Class names: `Company, Team, User, Membership, Measurable, Score, Rock, Milestone, Issue, Todo, Meeting, MeetingAttendee, MeetingRating, AppClock`. Export `Base`.

## 5. Seed loader — `app/seed.py`
CLI: `python -m app.seed [--reset] [--path PATH]` (run from `api/`). All log output goes to **stderr**; exit code 0 on success.

Public functions (my code will call them):
```python
def read_seed(path: Path | None = None) -> SeedData
    # Parse and validate seed.json with Pydantic models (extra="forbid" on records). Default path: Settings().seed_path.
    # Validate the company timezone with zoneinfo.

async def truncate_all(session: AsyncSession) -> None
    # TRUNCATE every domain table (all tables above except app_clock) RESTART IDENTITY CASCADE,
    # and reset issues_id_seq / todos_id_seq / meetings_id_seq so the next value is 1. Does not commit.

async def apply_seed(session: AsyncSession, seed: SeedData, *, reset: bool = False) -> dict[str, int]
    # If reset: truncate_all first. Then insert every record with INSERT ... ON CONFLICT (primary key) DO NOTHING,
    # in foreign-key order: companies, teams, users, memberships, measurables, scores, rocks, milestones,
    # issues, todos, meetings, meeting_attendees, meeting_ratings.
    # Then set each id sequence to max(existing numeric suffix of ids with that prefix, current value)
    # so new rows continue after the seed: next issue i10, next to-do t42, next meeting mt3.
    # Returns rows inserted per table. Does NOT commit (the caller owns the transaction).
```
CLI behaviour: open a session, `apply_seed(..., reset=args.reset)`; with `--reset` also `DELETE FROM app_clock`; commit; log `seed: inserted N rows (…per table…)` to stderr.

Field mapping from seed.json (keep every id exactly):
- `company` → companies; `teams[].company_id` = the company id; `users[].company_id` = the company id.
- `measurables[]`: goal `{type, value}` → `goal_type`, `goal_value`; `{type: "between", min, max}` → `goal_min`, `goal_max`. `sort_order` = position in the list (0-based). Parse numbers as `Decimal` (e.g. `Decimal(str(x))`, never via float arithmetic).
- `scores[]` → scores (`version` 1, `updated_at` NULL, `updated_by` NULL).
- `rocks[]`: `status` → `status`.
- `issues[]`: `source` null → both source columns NULL; else `source.measurable_id`, `source.week_start`.
- `todos[]` as-is.
- `meetings[]`: `current_section` = `'conclude'`, `section_started_at` = `started_at`, `summary` = NULL (the orchestrator fills summaries later). `attendee_ids` → `meeting_attendees` (`joined_at` = meeting `started_at`). `ratings` → `meeting_ratings` (`rated_at` = meeting `ended_at`).
- Ignore `meta`.

## 6. App factory and health — `app/main.py`, `app/api/*`, `app/schemas/meta.py`
```python
def create_app(settings: Settings | None = None, *, clock: Clock | None = None) -> FastAPI
```
- `FastAPI(title="yet-another-EOS API", version="0.1.0", docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json", lifespan=...)`.
- Lifespan: build engine + sessionmaker → `app.state.engine`, `app.state.sessionmaker`, `app.state.settings`; `app.state.clock` = the `clock` argument if given, else `FixedClock(settings.app_now)` when `app_clock == "fixed"`, else `await load_anchored_clock(engine, settings.app_now)`. Dispose the engine on shutdown.
- `app/api/router.py` builds `api_router = APIRouter(prefix="/api")` and includes `routes.health.router`; `create_app` includes `api_router`. (Others will add more routers here later — keep it a plain list of `include_router` calls.)
- `GET /api/health` → `200 {"status": "ok", "now": "<clock.now(), ISO-8601 UTC with Z>"}` after a `SELECT 1` through the session dependency. If the DB call fails → `503 {"error": {"code": "unavailable", "message": "Database unreachable"}}`. Response model `Health` in `app/schemas/meta.py` (`status: Literal["ok"]`, `now: datetime`) plus `ErrorBody` (`code: str`, `message: str`, `details: Any | None = None`) and `ErrorResponse` (`error: ErrorBody`).
- Module level: `app = create_app()` (for `uvicorn app.main:app`).
- Datetimes in JSON must serialize as UTC with a trailing `Z` (e.g. `2026-11-11T15:00:00Z`).

## 7. Docker — `Dockerfile`, `docker-entrypoint.sh`, `.dockerignore`
- Multi-stage on `python:3.12-slim`. Copy `uv` from `ghcr.io/astral-sh/uv:<the version from your local "uv --version">`. Stage `base`: install locked deps without dev (`uv sync --frozen --no-dev`), copy the code. Stage **`runtime`** (from base): non-root user, `PATH` includes the venv, `EXPOSE 8000`, `ENTRYPOINT ["./docker-entrypoint.sh"]`, `CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]`. Stage **`test`** (from base): also installs dev deps; `CMD ["pytest"]`.
- `docker-entrypoint.sh` (POSIX sh, `set -eu`, executable): run `alembic upgrade head` then `python -m app.seed`, **both with stdout redirected to stderr** (`1>&2`), then `exec "$@"`.
- `.dockerignore`: `.venv`, `__pycache__`, `.pytest_cache`, `.ruff_cache`, `*.pyc`.

## 8. Tests
`tests/conftest.py` fixtures (no `autouse` DB fixtures — tests that don't ask for the DB must run without Postgres):
- `test_database_url` (session, sync): env `TEST_DATABASE_URL` if set, else `postgresql+asyncpg://eos:eos@localhost:55432/eos_test_<first 8 hex of sha1(absolute path of the api dir)>` — so parallel checkouts never share a test DB.
- `migrated_database` (session, sync): drop the test database if it exists (`WITH (FORCE)`), create it (connect to the `postgres` maintenance DB with asyncpg inside `asyncio.run`), then run migrations with `subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], env={..., "DATABASE_URL": url}, cwd=<api dir>, check=True)`. Yields the URL.
- `engine` (function, async): `make_engine(migrated_database)`; before yielding: `truncate_all` + `apply_seed(read_seed(), reset=True)` + `DELETE FROM app_clock`, committed. Dispose after. **Create engines per test** — never share async engines/connections across event loops.
- `session` (function, async): an `AsyncSession` on that engine.
- `clock` (function): `FixedClock(datetime(2026, 11, 11, 15, 0, tzinfo=UTC))`.
- `app` (function, async): `create_app(Settings(database_url=migrated_database, app_clock="fixed"), clock=clock)` run inside `asgi_lifespan.LifespanManager`; depends on `engine` so data is seeded.
- `client` (function, async): `httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver")`.

Required tests (all must pass):
- `tests/db/test_constraints.py` — raw SQL via the session; each invalid case must raise `sqlalchemy.exc.IntegrityError` (or `DBAPIError` for trigger errors), each valid case must succeed. Cover at least:
  1. issue priority 6 and 0 rejected; 5 accepted;
  2. meeting rating 11 and 0 rejected;
  3. score value `'NaN'` rejected; score with a Tuesday `week_start` rejected;
  4. a second **open** issue with source (`m1`, `2026-11-02`) rejected (seed issue `i5` is open with that source); a new open issue for (`m4`, `2026-10-26`) accepted (the seeded one, `i6`, is solved);
  5. a second active meeting (`ended_at` NULL) for `team_lead` rejected; one active meeting each for two different teams accepted;
  6. issue owned by observer `u5` in `team_lead` rejected; issue in `team_lead` owned by `u6` (a team_member who is not in that team) rejected; issue in `team_sales` owned by admin `u1` (not a member) accepted;
  7. a `team_sales` to-do with `source_issue_id = 'i1'` (a `team_lead` issue) rejected;
  8. solving an issue without a note, or with a whitespace-only note, rejected; a note without `solved_at` rejected;
  9. a `team_sales` issue whose source measurable is `m1` (a `team_lead` measurable) rejected;
  10. a `between` measurable with `goal_min > goal_max` rejected;
  11. a rating on `mt1` by `u8` (not an attendee) rejected; in a newly inserted active `team_lead` meeting (facilitator `u2`), observer `u5` may be inserted as an attendee but not as a rater, and `u8` (not in `team_lead`) may not be inserted as an attendee;
  12. blank issue title (`'   '`) rejected;
  13. inserting an issue / to-do / meeting without an id yields `i10` / `t42` / `mt3`.
- `tests/db/test_seed.py`: row counts after seeding — companies 1, teams 3, users 9, memberships 11, measurables 7, scores 83, rocks 7, milestones 12, issues 9, todos 20, meetings 2, meeting_attendees 10, meeting_ratings 7; running `apply_seed` again (no reset) inserts 0 rows and keeps counts; a modified seeded row (e.g. solve `i1`) survives a non-reset seed and is restored by `reset=True`; exact values: score (`m2`, `2026-09-07`) == `Decimal("3.0")`, `i5` source == (`m1`, `2026-11-02`), `t28.done_at` == `2026-11-09T05:59:00Z`, `m3` goal is between 2 and 4.
- `tests/db/test_schema.py`: after migration, reflect the DB (`inspect` via `run_sync`) and assert the set of `(table, column, nullable)` equals the one from `Base.metadata` (ignore `alembic_version`), and that indexes `uq_issues_open_measurable_week` and `uq_meetings_one_active_per_team` exist.
- `tests/test_clock.py`: `FixedClock` now/advance/set; `AnchoredClock` with an injected fake `real_now` returns `app_now + elapsed`; `load_anchored_clock` called twice with the same `app_now` reuses the first anchor (simulated restart) and a different `app_now` creates a new one (DB test).
- `tests/test_health.py`: `GET /api/health` → 200, body `{"status": "ok", "now": "2026-11-11T15:00:00Z"}` with the fixed clock.

## Acceptance (run all of these from `api/`; every one must succeed)
```sh
uv sync
uv run ruff check . && uv run ruff format --check .
uv run alembic upgrade head && uv run alembic downgrade base && uv run alembic upgrade head
uv run python -m app.seed && uv run python -m app.seed      # second run inserts 0 rows
uv run python -m app.seed --reset
uv run pytest                                               # all green
docker build --target runtime -t yae-api:check .
docker build --target test -t yae-api-test:check .
```
(Do not start long-running servers; the orchestrator checks the running stack.)

## Final report (print at the end)
Files created; the exact acceptance command results (pass/fail with the pytest summary line); any deviation from this spec and why; anything you could not finish.
