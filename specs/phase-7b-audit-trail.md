# Spec 7b: an audit trail (who changed what, when), readable by admins

> **You are the implementation worker, not the orchestrator.** Ignore the orchestrator/delegation rules in `CLAUDE.md`: never run `glm-worker` or `glm-fleet`, implement everything yourself. Do not commit, push or switch branches.
>
> **Docker rules.** You need no Docker command. Never run `docker compose` (nothing against the project `yet-another-eos` or the containers `yet-another-eos-*` / `eos-web-dev`), never `docker rm`, `docker volume rm` or `docker system prune`. The API tests use the Postgres server on `localhost:55432`; `uv run pytest` creates and drops its own `eos_test_<hash>` database. Do not run `app.cli rules-report`.

You cannot ask questions. Where this spec is silent, pick the simplest option that matches the existing code and list it under "Deviations / choices" in your final report.

## Goal
Every change a user makes to a team's data is recorded as an audit event **in the same database transaction as the change** (so a refused or rolled-back request records nothing), and an admin can read a team's events, newest first, on an "Activity" page.

## Read first
`api/app/services/{scorecard,issues,todos,rocks,meetings}.py` (every function that changes data), `api/app/api/routes/*.py` (who calls them), `api/app/deps.py` (`team_reader`), `api/app/models.py` + `api/alembic/versions/0001_initial.py` + `0002_issue_sources.py`, `api/app/seed.py` (`DOMAIN_TABLES` is derived from the models, so a new model is truncated by `make reset` automatically), `api/app/services/scorecard.py` (`MONTHS`, `issue_title`), `api/tests/api/conftest.py` (`client_as`), `web/src/app/teams/[teamId]/page.tsx`, `web/src/components/team/team-access.tsx` (`PageFrame`, `TeamLoadError`), `web/src/lib/queries/keys.ts`, `web/src/lib/realtime/use-team-events.ts`, `web/src/lib/format.ts` (`formatDateTime`, `formatPlainDate`).

## 1. Database: migration `api/alembic/versions/0003_audit_events.py` (down_revision `0002`)
```sql
CREATE TABLE audit_events (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  team_id     text NOT NULL REFERENCES teams(id),
  actor_id    text NOT NULL REFERENCES users(id),
  at          timestamptz NOT NULL,
  action      text NOT NULL CHECK (action ~ '^[a-z]+\.[a-z_]+$'),
  target_type text NOT NULL CHECK (target_type IN ('score', 'issue', 'todo', 'meeting')),
  target_id   text NOT NULL CHECK (btrim(target_id) <> ''),
  details     jsonb NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX ix_audit_events_team_id ON audit_events (team_id, id DESC);
-- Append-only: rows can be added, never changed or deleted (TRUNCATE, used by `make reset`, still works).
CREATE FUNCTION trg_audit_events_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'audit_events is append-only'; END $$;
CREATE TRIGGER audit_events_append_only BEFORE UPDATE OR DELETE ON audit_events
  FOR EACH ROW EXECUTE FUNCTION trg_audit_events_append_only();
```
Working `downgrade()`. Mirror the table in `api/app/models.py` as `AuditEvent` (so `test_schema.py` passes and `truncate_all` includes it). `at` comes from the app clock (`now`), never SQL `now()`.

## 2. Recording: `api/app/services/audit.py`
- `async def record(session, *, team_id: str, actor: User, at: datetime, action: str, target_type: str, target_id: str, details: dict) -> None`: `session.add(AuditEvent(...))` (no commit; the route commits once). Values in `details` must be JSON-safe: Decimals as strings in plain form (`"8"`, `"3.4"`, never `"8.0000"`: use `format(value.normalize(), "f")`), dates as `YYYY-MM-DD`.
- Call it from the services, only when the change really happens. Each event stores the names and titles it needs (a snapshot), so describing it later needs no joins. Exactly these actions:

| action | target_type / target_id | details | when |
|---|---|---|---|
| `score.set` | `score` / `"{measurable_id}:{week_start}"` | `measurable_id, measurable_name, week_start, value, previous` (`previous` null if there was no score) | a PUT stores a value that differs from the previous one |
| `score.cleared` | same | `measurable_id, measurable_name, week_start, previous` | a PUT with `null` deletes an existing score |
| `issue.created` | `issue` / issue id | `title, priority, source` (`null`, or `{"kind": "scorecard"|"rock"|"todo", …}` as in the Issue's `source`) | `POST …/issues`, and every "Make it an Issue" that **created** (201) one; nothing when it returned an existing Issue (200) |
| `issue.priority_set` | `issue` / id | `title, from, to` (either may be null) | PATCH priority, only if it changed |
| `issue.solved` | `issue` / id | `title, resolution_note` | solve |
| `todo.created` | `todo` / id | `title, owner_id, owner_name, due_date, source_issue_id` | `POST …/issues/{i}/todos` |
| `todo.done` / `todo.reopened` | `todo` / id | `title` | PATCH done true when it wasn't done / false when it was |
| `meeting.started` | `meeting` / id | `{}` | start |
| `meeting.joined` | `meeting` / id | `{}` | the first join of that user only |
| `meeting.advanced` | `meeting` / id | `from, to` (section keys) | advance |
| `meeting.rated` | `meeting` / id | `rating, previous` (null the first time) | rate, only if it changed |
| `meeting.ended` | `meeting` / id | `section` (where it ended), `facilitator_id`, `facilitator_name` | end |

  Services that don't receive the acting user today (`set_priority`, `solve_issue`, `add_issue_todo`, `set_todo_done`) get a `user: User` parameter; update their routes. For `score.set`/`score.cleared`, read the previous value in `put_score` before writing (in the If-Match path you already have it). Don't change any response, status code or event the API sends today.

## 3. Reading
- `api/app/deps.py`: `team_admin` dependency = `team_reader` + `Forbidden("Only admins can read the activity log")` unless `user.role == "admin"`; `TeamAdmin = Annotated[TeamAccess, Depends(team_admin)]`.
- `api/app/schemas/audit.py`: `AuditEventOut {id: int, at: datetime, actor: UserRef, action: str, target_type: str, target_id: str, details: dict[str, Any], summary: str}`, `AuditPage {events: list[AuditEventOut], next_before: int | None}`.
- `describe(action, details) -> str` in `services/audit.py`, a pure function, the sentence after the actor's name, in company terms (week as "week of Nov 2", via `MONTHS`):
  - `score.set`: `set New deals closed, week of Nov 2 to 8 (was 7)`; when `previous` is null: `… to 8 (was empty)`
  - `score.cleared`: `cleared New deals closed, week of Nov 2 (was 7)`
  - `issue.created`: `created the Issue "Hiring pipeline is slow"`, plus ` from the Scorecard` / ` from a Rock` / ` from a To-Do` when it has a source
  - `issue.priority_set`: `set the priority of "…" to 2 (was 4)`, `(was none)`, or `cleared the priority of "…" (was 4)`
  - `issue.solved`: `solved "…"`; `todo.created`: `added the To-Do "…" for Casey Cho, due Nov 18`; `todo.done`: `marked "…" done`; `todo.reopened`: `marked "…" not done`
  - `meeting.started`: `started the meeting`; `meeting.joined`: `joined the meeting`; `meeting.advanced`: `moved the meeting to IDS` (Scorecard / IDS / Conclude); `meeting.rated`: `rated the meeting 9` (+ ` (was 8)`); `meeting.ended`: `ended the meeting`, + ` early, in Scorecard` / `in IDS` when the section isn't `conclude`, + ` (Blake Brooks was facilitating)` when the actor isn't the facilitator.
- Route `GET /api/teams/{team_id}/audit?limit=50&before=<id>` (`operation_id="listAuditEvents"`, summary "The team's audit trail, newest first (admins only)", new file `api/app/api/routes/audit.py`, included in `api/app/api/router.py`): `TeamAdmin`; `limit` 1–200, default 50; `before` optional (only events with `id < before`); newest first by id; `next_before` = the last event's id when there may be more (`len == limit`), else null. Only this team's events.
- Regenerate: `cd api && uv run python -m app.cli export-openapi`.

## 4. API tests (`api/tests/api/test_audit.py`, `api/tests/db/test_constraints.py`, a unit test for `describe`)
- Each action in the table produces exactly one event with the right `actor`, `action`, `target_type`, `target_id`, `details` and `summary` (drive them through the API as u2 Blake, admin reads as u1 Avery).
- Nothing is recorded for: a stale `If-Match` (412), "Make it an Issue" on an on-track cell (422) or a second click (200), an Observer's write (403), a second join, an unchanged score or priority.
- Admin (u1) → 200; Team Member (u2) → 403; Observer (u5) → 403; no session → 401. An admin reading `team_sales` sees none of Leadership's events.
- Paging: create more than `limit` events, read with `limit=2` and follow `next_before` to the end; newest first; no duplicates or gaps.
- The database refuses `UPDATE` and `DELETE` on `audit_events`; `truncate_all` still empties it.
- `describe` unit tests for every action and its variants (no DB).
- All existing tests pass unchanged (only add the `user` argument where you changed a service signature and a test calls it directly).

## 5. Web
- `cd web && npm run gen:api`.
- `web/src/lib/queries/keys.ts`: `activity: (teamId) => ["team", teamId, "activity"] as const`. `web/src/lib/queries/audit.ts`: `useActivity(teamId)` with `useInfiniteQuery` over `GET …/audit` (`limit: 50`, `getNextPageParam: (page) => page.next_before ?? undefined`).
- `use-team-events.ts`: on every `invalidate` and `meeting` event, also invalidate `queryKeys.activity(teamId)` (cheap: only an open Activity page has that query).
- New page `web/src/app/teams/[teamId]/activity/page.tsx` ("use client"), inside `PageFrame`:
  - Load the team with `useTeam`; on error reuse `TeamLoadError`. If `team.viewer.role !== "admin"`: an `EmptyState`-style message "Only admins can see the activity log." with a link back to the team.
  - Header: a link "← {team name}" back to the team page, then `h1` "Activity", and a muted line "Every change in this team, newest first · Times in {timeZoneLabel(timezone)}".
  - The list in a `SectionCard`-like card (reuse `SectionCard` with title "Activity" if it fits, else a bordered `rounded-xl` card): events grouped by company date with a small muted heading per day (`formatPlainDate`, weekday), each row `<li>`: time on the left (`h:mm AM`, muted, tabular numbers), then **actor name** in medium weight followed by the summary. Loading: skeleton rows. Empty: "No activity yet. Changes people make in this team show up here." Error: `ErrorState` with retry.
  - A "Load older" outline button at the bottom while there are more pages (disabled while fetching).
- Team page title row (`page.tsx`): for admins only, a ghost link button with `HistoryIcon` and the text "Activity" to `/teams/{teamId}/activity`, placed left of the `MeetingBanner` (wrap both in `<div className="flex flex-wrap items-center gap-2">`). Add `activityPath(teamId)` to `web/src/lib/routes.ts`.
- No new dependencies. Lint, typecheck and tests must pass.

## Scope
`api/alembic/versions/0003_audit_events.py` (new), `api/app/models.py`, `api/app/services/audit.py` (new), `api/app/services/{scorecard,issues,todos,rocks,meetings}.py`, `api/app/api/routes/{audit (new),issues,todos,rocks,scorecard,meetings}.py`, `api/app/api/router.py`, `api/app/deps.py`, `api/app/schemas/audit.py` (new), `api/openapi.json` (generated), API tests (new + signature-only updates), `web/src/lib/api/schema.d.ts` (generated), `web/src/lib/queries/{keys,audit (new)}.ts`, `web/src/lib/realtime/use-team-events.ts`, `web/src/lib/routes.ts`, `web/src/app/teams/[teamId]/activity/page.tsx` (new), `web/src/app/teams/[teamId]/page.tsx`. Nothing else.

## Acceptance (paste the evidence)
1. `cd api && uv run ruff check . && uv run ruff format --check . && uv run pytest` — all pass.
2. `cd web && npm ci` (if needed) `&& npm run lint && npm run typecheck && npm test` — all pass.
3. `git diff --stat` lists only files in the Scope.

## Final report
Files changed; the evidence; anything you couldn't do; "Deviations / choices".
