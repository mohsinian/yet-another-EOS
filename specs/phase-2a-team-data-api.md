# Spec 2a: Team data API (Scorecard, scores, Make it an Issue, Issues, To-Dos, Rocks)

> **You are the implementation worker, not the orchestrator.** Ignore the orchestrator/delegation rules in `CLAUDE.md`: never run `glm-worker` or `glm-fleet`, implement everything yourself. Do not commit, push or switch branches. Never run `docker compose down`, `docker rm`, `docker volume rm` or anything that stops or removes containers or volumes.

You are adding the team-data endpoints to an existing FastAPI backend for a Level 10 Meeting app (EOS-style). Another worker is building the meeting endpoints **in parallel** in other files. You cannot ask questions: where this spec is silent, choose the simplest conventional option and list it under "Deviations / choices" in your final report.

## Goal
Every endpoint in the table below works, is authorized, validated and documented in OpenAPI, publishes a team event after each change, and is covered by the tests listed under "Tests".

## Scope
Create or replace only these files (all under `api/`):
- `app/api/routes/scorecard.py`, `app/api/routes/issues.py`, `app/api/routes/todos.py`, `app/api/routes/rocks.py`. These exist as stubs with a `router = APIRouter(tags=[...])`. Keep the module names, the `router` variable and the tags. They are already included in `app/api/router.py`.
- `app/schemas/scorecard.py`, `app/schemas/issues.py`, `app/schemas/todos.py`, `app/schemas/rocks.py`
- `app/services/scorecard.py`, `app/services/issues.py`, `app/services/todos.py`, `app/services/rocks.py`
- `tests/api/test_scorecard.py`, `tests/api/test_make_issue.py`, `tests/api/test_make_issue_concurrency.py`, `tests/api/test_issues.py`, `tests/api/test_todos.py`, `tests/api/test_rocks.py`, `tests/api/test_team_data_authz.py`

**Do not create or modify anything else.** In particular not: `app/main.py`, `app/api/router.py`, `app/deps.py`, `app/errors.py`, `app/auth.py`, `app/models.py`, `app/db.py`, `app/clock.py`, `app/config.py`, `app/seed.py`, `app/cli.py`, `app/domain/*`, `app/services/events.py`, `app/services/teams.py`, `app/services/meeting_summary.py`, `app/services/report_data.py`, `app/schemas/common.py`, `app/schemas/teams.py`, `app/schemas/auth.py`, `app/schemas/meta.py`, `alembic/*`, `pyproject.toml`, `uv.lock`, `api/openapi.json`, any `conftest.py`, existing tests, and anything outside `api/`. Add no dependencies. If you believe a forbidden file needs a change, don't make it: describe it in your report.

## Read first (they define the patterns you must follow)
- `docs/PLAN.md` §1, §2.4–§2.9 (time rules, authz, data model, API conventions, endpoint table).
- `api/app/deps.py`: `TeamRead` / `TeamWrite` (authorization), `SessionDep`, `ClockDep`.
- `api/app/errors.py`: raise `NotFound`, `Conflict`, `PreconditionFailed`, `ValidationFailed` (422), `Forbidden`. The handler turns them into `{"error": {"code", "message", "details?"}}`.
- `api/app/api/routes/teams.py` + `api/app/services/teams.py`: **mirror this style** (thin route, queries in a service, Pydantic response model, `operation_id`, `summary`, `responses=`). Use `team_time_context()` for every date question and `owner_candidates()` for who may own a To-Do.
- `api/app/domain/rules.py` and `api/app/domain/timeutil.py`: **every business rule comes from here** (`measurable_status`, `todo_completion`, `is_overdue`, `rock_status`, `rock_progress`, `order_issues`, `weeks_ending`). Never re-implement a rule. `api/app/domain/report.py` has `SCORECARD_WEEKS = 13`; `api/app/services/report_data.py` has `goal_of(measurable)`.
- `api/app/services/events.py`: `publish_invalidate(session, team_id, *resources)`.
- `api/app/models.py`: tables and columns. `api/alembic/versions/0001_initial.py`: the real constraints (title ≤ 200, resolution note ≤ 2000, priority 1–5, partial unique index `uq_issues_open_measurable_week` with predicate `solved_at IS NULL AND source_measurable_id IS NOT NULL`).
- `api/tests/api/conftest.py` (`client_as`, `assert_error`) and `api/tests/conftest.py` (`app`, `session`, `clock` fixtures; the clock is a `FixedClock` at `2026-11-11T15:00:00Z`). Mirror `api/tests/api/test_auth.py` for test style.

## Conventions (apply to every endpoint)
1. **Routes are thin.** A route declares `access: TeamRead` (reads) or `access: TeamWrite` (writes), plus `session: SessionDep`, `clock: ClockDep`, calls one service function, and for writes ends with `await session.commit()`. **Services never commit.** They flush, and call `publish_invalidate(...)` before returning so the event is sent when the route commits.
2. **Time.** `now = clock.now()`. Calendar facts come from `ctx = await team_time_context(session, access.team, now)`: `ctx.today`, `ctx.current_week`, `ctx.last_closed_week`, `ctx.current_quarter`, `ctx.timezone`. Never call `datetime.now()`, `date.today()` or SQL `now()`.
3. **Team scoping.** Every query filters by `access.team.id`. A child id (measurable, issue, to-do) that isn't in this team → `NotFound("<Thing> not found")` (404), even if it exists in another team.
4. **Input models** use `model_config = ConfigDict(extra="forbid")`. Strings are stripped (`Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=N)]`), with N matching the database (titles 200, notes 2000). Ints are bounded (`Field(ge=1, le=5)`).
5. **Output models** serialize numbers as JSON numbers: score values and goals are `float` in responses (convert from `Decimal` at the boundary). Compute with `Decimal`, never floats. Datetimes are aware UTC (Pydantic prints them with `Z`). Dates are `date`.
6. **OpenAPI.** Every route has an `operation_id` (exactly as in the table), a one-line `summary`, a response model, and `responses={...}` listing its error statuses with `{"model": ErrorResponse}` (from `app.schemas.meta`). The frontend generates its TypeScript client from this schema, so names matter.
7. **Readable code.** The reader is learning FastAPI, so keep it plain: one function per job, short docstrings that say *why*, no metaprogramming, no generic base classes. Module docstring in every new file.
8. **Status of validation errors.** Domain-level rejections (non-Monday week, future week, cell not off track, ineligible owner) raise `ValidationFailed("<clear message>")` → 422.

## Response models (`app/schemas/*`)
Use `UserRef {id, name}` from `app/schemas/common.py` for every person.

```text
Goal          { type: "at_least"|"at_most"|"between"|"exactly", value: float|null, min: float|null, max: float|null }
ScoreCell     { week_start: date, value: float|null, status: "on_track"|"off_track"|"pending",
                version: int,             # 0 when there is no score
                open_issue_id: str|null } # the unsolved Issue made from this cell, if any
MeasurableRow { id, name, unit, owner: UserRef, goal: Goal, cells: ScoreCell[13] }   # cells oldest -> newest
Scorecard     { weeks: date[13], current_week: date, last_closed_week: date, measurables: MeasurableRow[] }

IssueSource   { measurable_id: str, measurable_name: str, week_start: date }
Issue         { id, title, owner: UserRef, priority: int|null, created_at, solved_at: datetime|null,
                resolution_note: str|null, source: IssueSource|null, version: int }

IssueRef      { id, title }
Todo          { id, title, owner: UserRef, due_date: date, done_at: datetime|null, created_at,
                overdue: bool, source_issue: IssueRef|null }
Completion    { due: int, done: int, rate_percent: int, meets_target: bool }
TodoCompletion{ week_start: date, target_percent: int (=90), completion: Completion|null }

Milestone     { id, title, due_date: date, done: bool, past_due: bool }   # past_due = not done and due_date < today
Rock          { id, title, owner: UserRef, quarter: str, set_status: "on_track"|"off_track"|"complete",
                status: "on_track"|"off_track"|"complete",   # computed by rock_status()
                progress_percent: int, milestones: Milestone[] }
```

## Endpoints
All paths start with `/api/teams/{team_id}`. "W" = `TeamWrite` (observers get 403), "R" = `TeamRead`.

| # | Method, path | Auth | operation_id | Request | Success |
|---|---|---|---|---|---|
| 1 | `GET /scorecard` | R | `getScorecard` | — | 200 `Scorecard` |
| 2 | `PUT /measurables/{measurable_id}/scores/{week_start}` | W | `putScore` | `ScoreUpdate`, optional `If-Match` header | 200 `ScoreCell` |
| 3 | `POST /measurables/{measurable_id}/scores/{week_start}/issue` | W | `makeIssueFromScore` | no body | 201 `Issue` (created) or 200 `Issue` (already existed) |
| 4 | `GET /issues?status=open\|solved` (default `open`) | R | `listIssues` | — | 200 `Issue[]` |
| 5 | `POST /issues` | W | `createIssue` | `IssueCreate` | 201 `Issue` |
| 6 | `PATCH /issues/{issue_id}` | W | `updateIssue` | `IssueUpdate`, optional `If-Match` | 200 `Issue` |
| 7 | `POST /issues/{issue_id}/solve` | W | `solveIssue` | `IssueSolve` | 200 `Issue` |
| 8 | `POST /issues/{issue_id}/todos` | W | `addIssueTodo` | `TodoCreate` | 201 `Todo` |
| 9 | `GET /todos?status=open\|done\|all` (default `open`) `&created_since=<datetime>` (optional) | R | `listTodos` | — | 200 `Todo[]` |
| 10 | `GET /todos/completion?week_start=<date>` (optional) | R | `getTodoCompletion` | — | 200 `TodoCompletion` |
| 11 | `PATCH /todos/{todo_id}` | W | `updateTodo` | `TodoUpdate` | 200 `Todo` |
| 12 | `GET /rocks` | R | `listRocks` | — | 200 `Rock[]` |

### 1. Scorecard
- `weeks = weeks_ending(ctx.current_week, SCORECARD_WEEKS)`, oldest first.
- Measurables of the team ordered by `sort_order, id`. For each week: `value` = that week's score or null; `status = measurable_status(goal_of(m), value, week, ctx.current_week)`; `version` = score's version or 0; `open_issue_id` = id of the issue with `source_measurable_id = m.id AND source_week_start = week AND solved_at IS NULL`, else null.
- Load scores and open issues for the whole team in **one query each** (no query per cell).

### 2. Edit a score (last save wins; optional lost-update protection)
- Body `ScoreUpdate { value: Decimal | None }` with `Field(max_digits=16, decimal_places=4, allow_inf_nan=False)`. The key `value` is required (null clears the score).
- 404 if the measurable isn't in the team. 422 if `week_start` isn't a Monday, or is after `ctx.current_week` ("Scores can't be entered for future weeks").
- **Without `If-Match`:** last save wins. `value` null → delete the row if it exists. Otherwise upsert in one statement: `INSERT … ON CONFLICT (measurable_id, week_start) DO UPDATE SET value = excluded.value, version = scores.version + 1, updated_at = excluded.updated_at, updated_by = excluded.updated_by` (new rows: version 1, `updated_at = now`, `updated_by = caller`).
- **With `If-Match`** (lost-update protection): accept `3`, `"3"` or `W/"3"`; anything that isn't a non-negative integer → 422. The value is the version the client last saw (0 = "I saw no score").
  - Expected 0: when inserting, use `INSERT … ON CONFLICT DO NOTHING`; when clearing, there's nothing to delete. If a row exists (or the insert did nothing) → 412.
  - Expected ≥ 1: `SELECT … FOR UPDATE` the row; if it is missing or its version differs → 412; else update (`version + 1`) or delete.
  - A 412 is `PreconditionFailed("This score was changed by someone else", details={"current": <ScoreCell as it is now>})`.
- Publish `publish_invalidate(session, team_id, "scorecard")`. Return the cell as it is after the write (status recomputed, `version` 0 after a delete, `open_issue_id` filled).

### 3. Make it an Issue (no duplicates, even under concurrent clicks)
- 404 measurable not in team. 422 non-Monday or future week. Compute the cell status exactly as in #1. If it isn't `off_track` → 422 "Only an off-track score can become an Issue".
- Title: `f"{measurable.name}, week of {MONTHS[week.month - 1]} {week.day}"` with `MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")` (no `strftime`, which depends on the locale). Example: `New deals closed, week of Nov 2`. Owner = caller, priority null, `created_at = now`.
- **The partial unique index is the dedupe mechanism.** Do not use a Python lock, an advisory lock or check-then-insert. Do exactly this:
  ```python
  stmt = (
      pg_insert(Issue)
      .values(team_id=..., title=..., owner_id=..., priority=None, created_at=now,
              source_measurable_id=m.id, source_week_start=week)
      .on_conflict_do_nothing(
          index_elements=[Issue.source_measurable_id, Issue.source_week_start],
          index_where=text("solved_at IS NULL AND source_measurable_id IS NOT NULL"),
      )
      .returning(Issue.id)
  )
  ```
  - A row came back → created: `publish_invalidate(session, team_id, "issues", "scorecard")`, respond **201**.
  - Nothing came back → another request won: `SELECT` the unsolved issue with that source and respond **200** with it (no event). In READ COMMITTED each statement sees the latest committed rows, so the winner's row is visible.
  - Nothing came back **and** the SELECT finds nothing (the winner's issue was solved in between): try the insert once more; if it still conflicts → 409.
  - Explain this in the service's docstring in 3–5 plain sentences; it will be quoted in the decision record.
- Route: `status_code=200` in the decorator, `response: Response` parameter, set `response.status_code = 201` when created. Document both in `responses=`.

### 4. List Issues
- `status=open`: unsolved issues ordered by the domain's `order_issues` (build `IssueFacts`, sort, map back by id). `status=solved`: solved issues ordered by `solved_at DESC, id`. Any other `status` → 422 (use a `Literal` query param).
- `source` filled from the measurable (join, not a query per issue).

### 5. Create an Issue
`IssueCreate { title: str (1–200, stripped), priority: int | None = None (1–5) }`. Owner = caller, `created_at = now`, no source. Publish `"issues"`. 201.

### 6. Set priority
`IssueUpdate { priority: int | None }`: **required key** (`Field(..., ge=1, le=5)`), null clears it. `SELECT … FOR UPDATE` the issue (team-scoped) → 404. Solved → 409 "Solved Issues can't be changed". `If-Match` parsed like #2 against `issue.version`; mismatch → 412 with `details={"current": <Issue>}`. Set priority, `version + 1`. Publish `"issues"`.

### 7. Solve
`IssueSolve { resolution_note: str (1–2000, stripped) }`. 404 / already solved → 409 "This Issue is already solved". Set `solved_at = now`, the note, `version + 1`. Publish `"issues", "scorecard"` (a solved issue frees its scorecard cell).

### 8. Add a To-Do to an Issue
`TodoCreate { title: str (1–200, stripped), owner_id: str (1–64) }`. Issue must be in the team (open **or** solved) → else 404. `owner_id` must be one of `owner_candidates(session, access.team)` → else 422 "That person can't own To-Dos in this team". `due_date = ctx.today + timedelta(days=7)`, `created_at = now`, `source_issue_id = issue.id`. Publish `"todos", "issues"`. 201.

### 9. List To-Dos
- `status=open`: `done_at IS NULL`, ordered `due_date, id`. `status=done`: ordered `done_at DESC, id`. `status=all`: the open list followed by the done list.
- `created_since` (optional, timezone-aware datetime; naive → 422): only To-Dos with `created_at >= created_since`. The meeting's Conclude section uses this to show "To-Dos created in this meeting".
- `overdue = is_overdue(TodoFacts(...), ctx.today)`. `source_issue` = `{id, title}` of the linked issue (join).

### 10. Completion rate
`week_start` defaults to `ctx.last_closed_week`; non-Monday → 422. `completion = todo_completion(<all team To-Dos as TodoFacts>, week_start, ctx.timezone)` (None → null). `target_percent = 90`.
Declare the `/todos/completion` route **before** any `/todos/{todo_id}` route in the module.

### 11. Done / undo
`TodoUpdate { done: bool }` (required). 404 if not in team. `done: true` → `done_at = now`, unless it's already done (keep the original `done_at`). `done: false` → `done_at = null`. Publish `"todos"`.

### 12. Rocks
Only Rocks with `quarter == ctx.current_quarter`, ordered by `id`. Milestones ordered `due_date, id`. `status = rock_status(rock.status, milestones, ctx.today)`, `progress_percent = rock_progress(rock.status, milestones)`, `set_status = rock.status`.

## Tests (all required; data comes from the seed; clock `2026-11-11T15:00:00Z`)
Use `client_as("u2")` etc. and `assert_error(...)` from `tests/api/conftest.py`. Use the `session` fixture for direct DB checks. Users: u1 admin (only seeded in team_lead), u2 team_member (team_lead + team_sales), u3/u4 team_member (team_lead), u5 observer (team_lead), u6 team_member (team_sales only), u8 team_member (team_ops).

**`test_scorecard.py`**
- u2 GET team_lead scorecard: `weeks` = the 13 Mondays `2026-08-17` … `2026-11-09`; `current_week` 2026-11-09, `last_closed_week` 2026-11-02.
- m1 statuses across the 13 weeks = `on,on,off,on,on,on,on,off,on,on,off,off,pending` (`on` = on_track, `off` = off_track).
- m5: `2026-10-19` value null + `off_track` (closed week, no score); `2026-11-09` value 520 + `on_track` (current week with a score).
- m3 goal = `{type: between, value: null, min: 2, max: 4}`; m2 `2026-09-07` value is the JSON number 3.0 and `on_track` (boundary).
- m1 `2026-11-02` `open_issue_id` = `i5`; m4 `2026-10-26` `open_issue_id` = null (i6 is solved). Seeded cells have `version` 1; empty cells 0.
- PUT m1 `2026-11-09` value 12 → `on_track`, version 1; PUT again 9 → `off_track`, version 2; PUT null → value null, `pending`, version 0.
- PUT future week `2026-11-16` → 422; Tuesday `2026-11-03` → 422; m6 (team_sales) under team_lead → 404; value `"NaN"` → 422; value `1e20` → 422; body `{}` → 422.
- `If-Match: 1` on m1 `2026-10-26` (seeded version 1) → 200, version 2; `If-Match: 1` again → 412 and `details.current.version == 2`; `If-Match: 0` on an existing score → 412; `If-Match: 0` on the empty m5 `2026-10-19` → 200; `If-Match: abc` → 422.
- Observer u5 PUT → 403.

**`test_make_issue.py`**
- u2 on (m1, `2026-10-26`) → 201, title `New deals closed, week of Oct 26`, owner u2, priority null, `source` = {m1, New deals closed, 2026-10-26}, `created_at` `2026-11-11T15:00:00Z`. Same call again → 200, same id. The scorecard cell now shows that `open_issue_id`.
- (m1, `2026-11-02`) → 200, returns `i5`.
- (m5, `2026-11-02`), closed week with no score → 201, title `Cash on hand, week of Nov 2`.
- On-track cell (m1, `2026-10-19`) → 422; pending current week (m1, `2026-11-09`) → 422; future week → 422; non-Monday → 422; m6 under team_lead → 404; observer → 403.
- After solving the created issue (endpoint #7), Make it an Issue on the same cell → 201 with a **new** id.

**`test_make_issue_concurrency.py`** (the brief requires this test)
- Four clients (u1, u2, u3, u4), 5 requests each = 20 requests fired together with `asyncio.gather` on (m1, `2026-10-26`): exactly one 201 and nineteen 200; all 20 bodies have the same `id`; a direct DB count of unsolved issues with that source is 1.
- Same for (m4, `2026-10-26`), where a *solved* issue (i6) already exists: exactly one new unsolved issue, and its id isn't `i6`.

**`test_issues.py`**
- Open list for team_lead: ids `["i2", "i1", "i5", "i3", "i4"]`. Solved list: `["i6", "i7"]`. `i5.source == {measurable_id: m1, measurable_name: New deals closed, week_start: 2026-11-02}`.
- Create `{"title": "  Pricing page is confusing  ", "priority": 3}` → 201, title stripped, owner u2. Priority 6 → 422; title `"   "` → 422; title of 201 chars → 422; unknown field → 422.
- PATCH i4 priority 5 → open order becomes `["i4", "i2", "i1", "i5", "i3"]` (i4 is the oldest). PATCH priority null → i4 last again. `If-Match` with a stale version → 412 with `details.current`.
- Solve i1 with a note → solved list includes i1, open list doesn't; the note is stored stripped. Solve with `""` / `"   "` / missing note → 422; solve i1 again → 409; PATCH solved i1 → 409.
- Another team's child: u2 (in both teams) PATCH `/teams/team_sales/issues/i1` → 404.
- Add To-Do to i3 `{title: "Draft weekend rota", owner_id: "u4"}` → 201, `due_date` `2026-11-18`, `source_issue` `{id: i3, title: Support coverage on weekends}`. Owner u5 (observer) → 422; owner u6 (not in team_lead) → 422; u1 (admin, not seeded in team_sales) as owner on team_sales issue i8 → 201.

**`test_todos.py`**
- Open list for team_lead: `["t12", "t31", "t30", "t32"]` with overdue `[true, true, false, false]` (t30 is due today, so not overdue).
- Done list starts with `t29`, `t28`. `t30.source_issue == {id: i6, title: Payroll runs, week of Oct 26}`.
- `status=all&created_since=2026-11-04T15:00:00Z` → `["t30", "t32"]`. Naive `created_since=2026-11-04T15:00:00` → 422.
- Completion: default → `{week_start: 2026-11-02, target_percent: 90, completion: {due: 10, done: 9, rate_percent: 90, meets_target: true}}`; `week_start=2026-10-26` → `{3, 2, 67, false}`; `week_start=2026-09-21` → `completion: null`; a Tuesday → 422.
- PATCH t12 `{done: true}` → `done_at` `2026-11-11T15:00:00Z`, `overdue` false. Advance the clock 1 minute and PATCH done again → `done_at` unchanged. `{done: false}` → `done_at` null, overdue true. `t40` (team_sales) via team_lead → 404. Body `{}` → 422. Observer → 403.

**`test_rocks.py`**
- team_lead: `[(r1, on_track, 33), (r2, off_track, 13), (r3, complete, 100), (r4, off_track, 0), (r5, on_track, 0)]` as `(id, status, progress_percent)`; r2 `set_status` is `on_track`; r2 has 8 milestones; ms5 `past_due` true, ms4 (done) false; r1's ms2 (due today) `past_due` false.
- With the clock set to `2027-01-05T15:00:00Z` (`clock.set(...)`), the list is `[]` (next quarter).

**`test_team_data_authz.py`** (the brief requires these)
Build one parametrized list of every endpoint in this spec (method, path, valid JSON body) against `team_lead`, using ids that exist there (m1, a past Monday, i3, t12, …):
- no session → 401 on every endpoint;
- u6 (Sales only) → 403 on every endpoint, reads included ("a Team Member reading another team's data is refused");
- u5 (observer) → every GET 200, every write 403 ("an Observer write is refused");
- u1 (admin, not seeded into team_ops) → `GET /teams/team_ops/scorecard` 200 and `POST /teams/team_ops/issues` 201.

## Acceptance (run from `api/`; every command must succeed)
```sh
uv sync
uv run ruff check . && uv run ruff format --check .
uv run pytest                     # everything green: the existing tests plus yours
uv run python -m app.cli export-openapi --out /tmp/openapi-2a.json   # schema builds; do NOT overwrite api/openapi.json
```
The dev Postgres runs in Docker at `127.0.0.1:55432` (user/password `eos`); the test fixtures create their own database there. Don't start long-running servers.

## Final report (print at the end)
Files created or changed; the exact acceptance results (pytest summary line); every deviation or choice you made and why; anything unfinished.
