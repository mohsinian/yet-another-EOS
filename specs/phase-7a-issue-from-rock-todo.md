# Spec 7a: "Make it an Issue" from an off-track Rock or an overdue To-Do

> **You are the implementation worker, not the orchestrator.** Ignore the orchestrator/delegation rules in `CLAUDE.md`: never run `glm-worker` or `glm-fleet`, implement everything yourself. Do not commit, push or switch branches.
>
> **Docker rules.** You need no Docker command for this task. Never run `docker compose` (in particular nothing against the project `yet-another-eos` or the containers `yet-another-eos-*` / `eos-web-dev`), never `docker rm`, `docker volume rm` or `docker system prune`. The API tests use the Postgres server already listening on `localhost:55432`; `uv run pytest` creates and drops its own `eos_test_<hash>` database there and never touches the app's `eos` database.

You cannot ask questions. Where this spec is silent, pick the simplest option that matches the existing code and list it under "Deviations / choices" in your final report.

## Goal
Today an off-track Scorecard cell can become an Issue ("Make it an Issue"), with at most one unsolved Issue per cell, enforced by a partial unique index and an `INSERT … ON CONFLICT DO NOTHING` so that 20 concurrent clicks create exactly one Issue (one 201, the others 200 with the same id). Add the same action, with the **same no-duplicates rule**, for an **off-track Rock** and an **overdue To-Do**, through the API and the team page.

## Read first (mirror these)
- `api/app/services/scorecard.py`: `issue_title`, `_insert_source_issue`, `_open_source_issue`, `make_issue_from_score` (the pattern to reuse, including its docstring's reasoning).
- `api/app/api/routes/scorecard.py`: the `makeIssueFromScore` route (201 vs 200, `ERRORS`, 409).
- `api/app/services/issues.py` (`issue_views`, `solve_issue`), `api/app/schemas/issues.py`, `api/app/services/rocks.py` + `api/app/schemas/rocks.py`, `api/app/services/todos.py` + `api/app/schemas/todos.py`, `api/app/domain/rules.py` (`rock_status`, `is_overdue`), `api/app/services/events.py` (`publish_invalidate`, resource names).
- `api/alembic/versions/0001_initial.py` and `api/app/models.py` (the migration owns the schema; models mirror it; `api/tests/db/test_schema.py` checks they agree).
- Tests to mirror: `api/tests/api/test_make_issue.py`, `api/tests/api/test_make_issue_concurrency.py`, `api/tests/db/test_constraints.py`.
- Web: `web/src/lib/queries/scorecard.ts` (`useMakeIssue`), `web/src/components/team/score-cell.tsx` (`handleMakeIssue`, the flag + plus icon, the toast with a "View" action), `web/src/components/team/rocks-section.tsx`, `web/src/components/team/todo-row.tsx` (the outline `Badge` rendered as a button for the source-Issue chip), `web/src/components/team/issue-row.tsx` (the source chip), `web/src/lib/format.ts` (`issueSourceLabel`) and `web/src/lib/format.test.ts`.

## 1. Database: migration `api/alembic/versions/0002_issue_sources.py` (revision `0002`, down_revision `0001`)
Raw SQL in the style of 0001, with a working `downgrade()`:
```sql
ALTER TABLE rocks ADD CONSTRAINT uq_rocks_id_team UNIQUE (id, team_id);
ALTER TABLE todos ADD CONSTRAINT uq_todos_id_team UNIQUE (id, team_id);
ALTER TABLE issues ADD COLUMN source_rock_id text, ADD COLUMN source_todo_id text;
ALTER TABLE issues ADD CONSTRAINT fk_issues_source_rock FOREIGN KEY (source_rock_id, team_id) REFERENCES rocks (id, team_id);
ALTER TABLE issues ADD CONSTRAINT fk_issues_source_todo FOREIGN KEY (source_todo_id, team_id) REFERENCES todos (id, team_id);
ALTER TABLE issues ADD CONSTRAINT ck_issues_one_source CHECK (num_nonnulls(source_measurable_id, source_rock_id, source_todo_id) <= 1);
CREATE UNIQUE INDEX uq_issues_open_rock ON issues (source_rock_id) WHERE solved_at IS NULL AND source_rock_id IS NOT NULL;
CREATE UNIQUE INDEX uq_issues_open_todo ON issues (source_todo_id) WHERE solved_at IS NULL AND source_todo_id IS NOT NULL;
```
Mirror all of it in `api/app/models.py` (columns, constraints, indexes with `postgresql_where`) so `test_schema.py` passes. The seed and the rules report are unchanged (seeded Issues only have Scorecard sources).

## 2. API
### Schemas
- `api/app/schemas/issues.py`: the source becomes a discriminated union on `kind`:
  ```python
  class ScorecardIssueSource(BaseModel):   # "The Scorecard cell an Issue was made from."
      kind: Literal["scorecard"] = "scorecard"
      measurable_id: str
      measurable_name: str
      week_start: date
  class RockIssueSource(BaseModel):        # "The off-track Rock an Issue was made from."
      kind: Literal["rock"] = "rock"
      rock_id: str
      rock_title: str
  class TodoIssueSource(BaseModel):        # "The overdue To-Do an Issue was made from."
      kind: Literal["todo"] = "todo"
      todo_id: str
      todo_title: str
  IssueSource = Annotated[ScorecardIssueSource | RockIssueSource | TodoIssueSource, Field(discriminator="kind")]
  ```
  `Issue.source: IssueSource | None`. Make sure `kind` is **required** in the generated OpenAPI output schema (so the TypeScript type has `kind: "scorecard"` etc., not optional); if the default makes it optional, drop the default and pass `kind=` explicitly where you build them.
- `api/app/schemas/rocks.py` `Rock`: add `open_issue_id: str | None = Field(description="The unsolved Issue made from this Rock, if any")`.
- `api/app/schemas/todos.py` `Todo`: add `open_issue_id: str | None = Field(description="The unsolved Issue made from this To-Do, if any")`.

### Services
- Generalise the Scorecard helpers into one shared helper in `api/app/services/issues.py` (for example `insert_source_issue_once(...)` + a lookup for the open one) that all three "make it an Issue" paths use: insert with `ON CONFLICT DO NOTHING` on that source's partial unique index (`index_elements` + `index_where` exactly matching the index), on conflict read the winner's open Issue and return it with `created=False`, if it was solved in between try the insert once more, a second conflict is `Conflict("This Issue was just changed by someone else; try again")`. Only a real insert publishes an event. **`make_issue_from_score` must keep its exact behaviour and its tests must pass unchanged** (only the `source` shape gains `kind`).
- `issue_views`: build the right source variant for each Issue, loading Measurable names, Rock titles and To-Do titles in at most one query each (no query per Issue).
- `make_issue_from_rock(session, team, user, rock_id, now) -> tuple[IssueOut, bool]` (in `services/rocks.py`): the Rock must belong to the team (else `NotFound`), and its **computed** status (`rock_status(...)` with its Milestones and `today` in company time, exactly as `list_rocks` computes it) must be `off_track`, else `ValidationFailed("Only an off-track Rock can become an Issue")`. Title: `f"{rock.title}, off track"`.
- `make_issue_from_todo(session, team, user, todo_id, now) -> tuple[IssueOut, bool]` (in `services/todos.py`): the To-Do must belong to the team (else `NotFound`) and be overdue by `is_overdue` with `today` in company time, else `ValidationFailed("Only an overdue To-Do can become an Issue")`. Title: `f"{todo.title}, overdue"`.
- Titles must fit the 200-character limit: if `"<source title>, off track"` (or `", overdue"`) is longer than 200 characters, shorten the source title and end it with `…` so the whole title is exactly 200 characters. Owner = the caller, priority = null, `created_at = now`.
- Events: a new Issue from a Rock publishes `publish_invalidate(session, team.id, "issues", "rocks")`; from a To-Do, `"issues", "todos"`. `solve_issue` must also publish `"rocks"` and `"todos"` (besides `"issues"` and `"scorecard"`), because solving frees the source.
- `list_rocks` and the To-Do list: fill `open_issue_id` with one extra query per list (not per row).

### Routes
- `POST /api/teams/{team_id}/rocks/{rock_id}/issue`, `operation_id="makeIssueFromRock"`, summary "Make an Issue from an off-track Rock (one open Issue per Rock)", in `api/app/api/routes/rocks.py`.
- `POST /api/teams/{team_id}/todos/{todo_id}/issue`, `operation_id="makeIssueFromTodo"`, summary "Make an Issue from an overdue To-Do (one open Issue per To-Do)", in `api/app/api/routes/todos.py`.
- Both: `TeamWrite`, `ClockDep`, 201 when created / 200 when it already existed (same `responses=` documentation as `makeIssueFromScore`, including 409 and 422), commit once in the route.
- Then regenerate the contract: `cd api && uv run python -m app.cli export-openapi`.

### API tests (new files `api/tests/api/test_make_issue_rock_todo.py` and `api/tests/api/test_make_issue_rock_todo_concurrency.py`, plus constraint tests in `api/tests/db/test_constraints.py`)
At the default `APP_NOW` the seed has Rock `r2` (team_lead) off track and To-Dos `t12` and `t31` (team_lead) overdue; find an on-track Rock, a `complete` Rock and a not-overdue / done To-Do in `api/seed/seed.json`.
- Off-track Rock → 201, `source == {"kind": "rock", "rock_id": "r2", "rock_title": …}`, title ends with ", off track", owner is the caller, priority null; again → 200 with the same id; `GET …/rocks` shows `open_issue_id` for r2; solve the Issue → `open_issue_id` is null again and a new click → 201 with a new id.
- On-track Rock and complete Rock → 422 `validation_error`. A Rock of another team (from team_lead's URL) → 404. Observer (u5) → 403. Team Member of another team → 403.
- The same matrix for To-Dos (overdue → 201 …; not overdue → 422; done → 422; other team → 404; observer → 403), and `GET …/todos` shows `open_issue_id`.
- A long title (set a To-Do's title to 200 characters directly in the DB) gives an Issue title of exactly 200 characters ending with ", overdue".
- Concurrency, mirroring `test_make_issue_concurrency.py`: 20 concurrent requests from 4 users for r2 → exactly one 201, nineteen 200, one id, one unsolved Issue in the DB; the same for t12.
- Constraints: two sources on one Issue is rejected (`ck_issues_one_source`); a second unsolved Issue for the same Rock / To-Do is rejected by the unique index (and allowed once the first is solved); a `source_rock_id` of another team's Rock is rejected by the foreign key.
- Existing Scorecard "make it an Issue" tests: update only the expected `source` dicts (they gain `"kind": "scorecard"`); no other change.

## 3. Web
- Regenerate types: `cd web && npm run gen:api`.
- `web/src/lib/queries/rocks.ts`: `useMakeIssueFromRock(teamId)` → `mutate({ rockId })`, returns `{ issue, created }` (201 vs 200) like `useMakeIssue`; on success invalidate the `issues` and `rocks` resources. `web/src/lib/queries/todos.ts`: `useMakeIssueFromTodo(teamId)` → `mutate({ todoId })`, invalidates `issues` and `todos`.
- `web/src/lib/format.ts` `issueSourceLabel(source)`: scorecard → unchanged ("New deals closed · week of Nov 2"); rock → "Rock · {rock_title}"; todo → "To-Do · {todo_title}". Tests in `format.test.ts` for all three.
- `issue-row.tsx` source chip: keep the chip; its icon and target depend on `kind`: scorecard → `FlagIcon`, reveals `"scorecard"` (as now); rock → `TargetIcon`, reveals `"rocks"`; todo → `ListTodoIcon`, reveals `` `todo-${source.todo_id}` `` with fallback `"todos"`.
- **Rocks** (`rocks-section.tsx`): `RockItem` gets `teamId` and `canWrite` (`team.data?.viewer.can_write`).
  - Collapsed row: when `rock.open_issue_id` is set, after the status badge show `<FlagIcon className="size-3.5 fill-current text-primary" role="img" aria-label="Issue open" />`.
  - Expanded content: after the Milestones (or "No milestones."), an action line `<div className="px-4 pt-1 pb-2">`:
    - if `rock.open_issue_id`: an outline `Badge` rendered as a `<button type="button">` (the same pattern as the To-Do's source-Issue chip) with `<FlagIcon className="fill-current" />` and the text "Issue open", which reveals `` `issue-${rock.open_issue_id}` `` with fallback `"issues"`;
    - else if `canWrite && rock.status === "off_track"`: `<Button variant="outline" size="sm">` with the score cell's flag + plus icon and the text "Make it an Issue", disabled while pending. On success the same toast as the score cell ("Issue created" / "Already an Issue", description = the Issue title, action "View" revealing the Issue); on error `toast.error("Couldn't make it an Issue", { description: errorMessage(error) })`.
- **To-Dos** (`todo-row.tsx`), in the second (meta) line after the due date and after the source-Issue chip if any:
  - if `todo.open_issue_id`: `·` then an outline `Badge` button with `<FlagIcon className="fill-current" />` "Issue open", revealing the Issue (fallback `"issues"`);
  - else if `canWrite && todo.overdue && todo.done_at === null`: `·` then an outline `Badge` button with the flag + plus icon and "Make it an Issue", disabled while pending, same toasts as above.
- Keep the existing look; no new components or dependencies. Accessible names: the buttons' visible text is their name.

## Scope (create or edit only these)
`api/alembic/versions/0002_issue_sources.py` (new), `api/app/models.py`, `api/app/schemas/{issues,rocks,todos}.py`, `api/app/services/{issues,scorecard,rocks,todos}.py`, `api/app/api/routes/{rocks,todos}.py`, `api/openapi.json` (generated), the API tests named above (new + updated `test_make_issue.py` source dicts + `test_constraints.py`), `web/src/lib/api/schema.d.ts` (generated), `web/src/lib/queries/{rocks,todos}.ts`, `web/src/lib/format.ts`, `web/src/lib/format.test.ts`, `web/src/components/team/{rocks-section,todo-row,issue-row}.tsx`. Nothing else (no README/docs, no seed, no rules report, no new dependencies).

## Acceptance (paste the evidence in your report)
1. `cd api && uv run ruff check . && uv run ruff format --check . && uv run pytest` — all pass (there were 295 tests before).
2. `cd web && npm ci` (if `node_modules` is missing) `&& npm run lint && npm run typecheck && npm test` — all pass.
3. `git diff --stat` lists only files in the Scope.
(Do not run `app.cli rules-report`: it would open the app's own database. The golden rules-report tests in pytest already cover it.)

## Final report
Files changed; the evidence above; anything you couldn't do; "Deviations / choices".
