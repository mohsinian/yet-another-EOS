# Build Plan: L10 Meeting App (Ninety EOS-style assessment)

Status: **draft for approval**. We execute it phase by phase, and you approve each phase before the next starts. Each step ends with a review, the test run, and a commit.
Repo: **`yet-another-EOS`**. Deadline: **Sat 2026-11-28 23:59 EST** (= Sun 10:59 your time, UTC+6). We aim to submit Saturday. Open decisions are in §8.

Owner legend: **ME** = orchestrator (Claude, judgment / core rules / security / review), **GLM** = `glm-worker` / `glm-fleet` (bulk implementation from a written spec in `specs/`), **YOU** = needs you.

---

## 0. What we must deliver (checklist)

| # | Deliverable | Where |
|---|---|---|
| D1 | Public Git repo | GitHub (`mohsinian/<name>`) |
| D2 | `docker compose up` starts db + api + web with seed loaded; seed safe to rerun | `compose.yaml` |
| D3 | Rules report command → JSON in the README format; committed as `rules_report.json` | `make rules-report` |
| D4 | Tests from one unattended command: rule tests (boundary per rule), API tests (cross-team read refused, observer write refused, concurrent Make-it-an-Issue → 1 Issue), 1 Playwright test with 2 browsers | `make test` |
| D5 | Fixture + clock strategy note, and one committed failure artifact (Playwright trace) | `docs/testing.md`, `docs/artifacts/` |
| D6 | README ≤ 2 pages: setup, test command, assumptions, known limitations, AI tools used and where | `README.md` |
| D7 | Decision record, 1 page, covering the five 2.8 items | `DECISIONS.md` |
| D8 | Documented REST API | `/api/docs` (OpenAPI) + `docs/api.md` |
| D9 | Video ≤ 7 min: core journey, two browsers in one meeting, main decisions | YOU record; ME write the script |

Evaluation weights to optimise for: data model/API 20, real-time/concurrency/rules 20, usability 15, security 15, testing 15, frontend quality 10, docs 5. **Rules correctness and authz tests are cheap points: they're done first and locked by golden tests.**

---

## 1. Ground truth about time (the traps)

- Company TZ `America/Chicago`. **DST ends Sun 2026-11-01 02:00 CDT** → weeks before it start at `05:00Z`, weeks after at `06:00Z`.
- Default `APP_NOW = 2026-11-11T15:00:00Z` = Wed 09:00 CST. Today = `2026-11-11`. Current week `2026-11-09`, last closed week `2026-11-02`. 13-week window `2026-08-17 … 2026-11-09`.
- Deliberate boundary records in the seed:
  - `t11` done `2026-11-02T05:30Z` = Sun Nov 1 23:30 **CST** → counts for week Oct 26. (A fixed UTC-5 offset gets this wrong.)
  - `t28` done `2026-11-09T05:59Z` = Sun 23:59 → counts for week Nov 2. `t29` done `06:01Z` = Mon 00:01 → does **not**.
  - Week Nov 2 completion is **exactly 90 %** → meets target.
  - `ms2` due today (Nov 11) → not past due; `ms5` due Nov 10 → past due → `r2` off track.
  - `r2` progress 1/8 = 12.5 % → **13** (half up). `mt2` rating 33/4 = 8.25 → **8.3** (half up; Python `round()` gives 8.2 — use `Decimal`).
  - `m5` has no score for Oct 19 and Nov 2 (closed → off track) but has one for the current week Nov 9 (→ evaluated, on track, not pending).
  - Boundary scores: `m1` 10 ≥ 10, `m2` 3.0 ≤ 3.0, `m3` 2 and 4 within [2,4], `m5` 500 ≥ 500 → all on track.
- Rules of thumb in code: all date math server-side via `zoneinfo`; week bounds are `[Mon 00:00 local, next Mon 00:00 local)` converted to UTC; "done by end of week" = `done_at < next_week_start_utc`; numbers are `NUMERIC` in Postgres and `Decimal` in Python.

---

## 2. Architecture decisions (the ones the decision record will defend)

### 2.1 Stack and versions (pinned at scaffold time)
Fixed by the brief (2.7): Next.js + TypeScript, shadcn/ui, Tailwind, FastAPI, Postgres with migrations, docker compose, and Playwright for E2E. Everything else below is a conventional pick inside that stack: ORM and driver, migration tool, server-state library, typed API client, forms, proxy. Each gets a one-line "why" in the README, so you can defend it on the call.
- **API**: Python 3.12 (uv), FastAPI, SQLAlchemy 2 async + asyncpg, Alembic, Pydantic v2, pydantic-settings, itsdangerous (signed session cookie), tzdata. SSE uses Starlette's own `StreamingResponse` (no extra library; sse-starlette was dropped in Phase 2). Tests: pytest, pytest-asyncio, httpx. Lint: ruff.
- **Web**: Next.js 16.4 (App Router, TS strict), React 19, Tailwind 4, shadcn/ui, TanStack Query 5, openapi-typescript + openapi-fetch (types generated from the API's OpenAPI), react-hook-form + zod 4, lucide-react. npm (not the Windows pnpm on PATH).
- **E2E**: `@playwright/test` 1.56.1 in its own `e2e/` package, run in `mcr.microsoft.com/playwright:v1.56.1-noble`.
- **Compose layout**: one compose project (`name: yet-another-eos`) with one container per concern: `db` (Postgres), `api` (FastAPI), `web` (Next.js), `edge` (Caddy). Each has its own image or Dockerfile, healthcheck and `depends_on: condition: service_healthy`, on one shared network, with a named volume for the db only. The test stack is a separate project (`l10-test`, `compose.test.yaml`) so tests never touch dev data.
- **Infra**: Postgres 16 (compose), Caddy as the single origin (`http://localhost:8080`: `/api/*` → api, rest → web). Caddy streams SSE without buffering. Local dev uses the WSL Postgres 14 + Next rewrites.

### 2.2 Repo layout
The layout as planned. The final tree differs in small ways: loaders live in `services/report_data.py` (no `repo/` package), the rules report runs through `app/cli.py` (no `scripts/rules-report.sh`), and the E2E test is `e2e/tests/meeting.spec.ts`. Test counts in the dated status lines below are as of that date.
```
README.md  DECISIONS.md  rules_report.json  compose.yaml  compose.test.yaml  Caddyfile  Makefile
docs/  (PLAN.md, api.md, testing.md, artifacts/)      specs/  (worker specs = AI-usage evidence)
scripts/ (test.sh, rules-report.sh)
api/   pyproject.toml uv.lock Dockerfile docker-entrypoint.sh alembic/ seed/seed.json
       app/{main.py, config.py, clock.py, db.py, models.py, auth.py, deps.py, errors.py,
            domain/{timeutil.py, rules.py, report.py},   # pure, no I/O
            repo/ (loaders → domain dataclasses), services/ (transactions + notify),
            api/routes/{auth,teams,scorecard,issues,todos,rocks,meetings,events}.py,
            schemas/ (Pydantic I/O), realtime/broker.py, seed.py, cli.py}
       tests/{unit/, api/, db/, golden/}
web/   Next app: src/app, src/components/{scorecard,issues,todos,rocks,meeting,shell,ui},
       src/lib/{api (generated schema + client), queries, realtime, format}
e2e/   package.json playwright.config.ts tests/meeting-sync.spec.ts
```

### 2.3 Clock
- `Clock` interface with `now()`. Three implementations:
  - `FixedClock(at)` + `advance()` for tests and the rules report (report prints `now` = `APP_NOW` exactly).
  - `AnchoredClock` for the running app: `now = APP_NOW + (real_now − real_anchor)`. The anchor is stored in table `app_clock(app_now PK, real_anchor)` on first boot, so restarts and multiple workers agree and timers survive an API restart. Changing `APP_NOW` starts a new anchor.
- Why ticking: the meeting timer needs elapsed time, and new Issues/To-Dos need distinct, ordered `created_at` inside the meeting window. A frozen clock would break both.
- Rule: **never** use DB `now()` / `server_default=func.now()` for business timestamps. Every timestamp comes from the injected clock.

### 2.4 Auth and authorization
- Login = seeded user switcher. `POST /api/auth/login {user_id}` sets an httpOnly, SameSite=Lax, signed cookie (`itsdangerous`, `SESSION_SECRET`). The user is re-loaded from the DB on every request.
- Admins are treated as **implicit members of every team** (see assumptions).
- FastAPI dependencies: `current_user` (401), `team_reader(team_id)` (403 for any team the user can't read, including nonexistent ids, so ids can't be probed), `team_writer(team_id)` (reader + role ≠ observer → 403). Every route is nested under `/api/teams/{team_id}/…`, and every child lookup filters by `team_id`, so a guessed child id from another team is a 404.
- CSRF: SameSite=Lax + mutating routes accept only `application/json` + no CORS (single origin).
- DB-level backstop: trigger `assert_can_own(user, team)` on owner/facilitator/rater columns rejects observers and non-members (admins allowed).

### 2.5 Data model (Postgres; text PKs keep seed ids; new rows get `prefix || nextval(seq)`, e.g. `i10`, `t42`, `mt3`)
| Table | Key columns and constraints |
|---|---|
| `companies` | id, name, timezone |
| `teams` | id, company_id FK, name |
| `users` | id, company_id FK, name, email UNIQUE, role CHECK in (admin, team_member, observer) |
| `memberships` | PK(team_id, user_id) |
| `measurables` | id, team_id, name, owner_id, unit, sort_order, goal_type CHECK in (at_least, at_most, between, exactly), goal_value / goal_min / goal_max NUMERIC with CHECK shape-per-type and min ≤ max; UNIQUE(id, team_id) |
| `scores` | PK(measurable_id, week_start), value NUMERIC NOT NULL CHECK (value <> 'NaN'), CHECK isodow(week_start)=1, version INT, updated_at, updated_by |
| `rocks` | id, team_id, title, owner_id, quarter CHECK `^\d{4}-Q[1-4]$`, seeded_status CHECK in (on_track, off_track, complete) |
| `milestones` | id, rock_id FK, title, due_date DATE, done BOOL |
| `issues` | id, team_id, title CHECK 1..200 trimmed, owner_id, priority SMALLINT NULL CHECK 1..5, created_at, solved_at, resolution_note, version; source_measurable_id + source_week_start (both or neither); composite FK (source_measurable_id, team_id) → measurables; CHECK solved ⇔ non-blank note; CHECK solved_at ≥ created_at; UNIQUE(id, team_id); **partial UNIQUE (source_measurable_id, source_week_start) WHERE solved_at IS NULL** |
| `todos` | id, team_id, title, owner_id, due_date DATE, done_at, created_at, source_issue_id; composite FK (source_issue_id, team_id) → issues(id, team_id) |
| `meetings` | id, team_id, facilitator_id, started_at, ended_at, current_section CHECK in (scorecard, ids, conclude), section_started_at, summary JSONB; CHECK ended ⇔ summary present; **partial UNIQUE (team_id) WHERE ended_at IS NULL** (one active meeting per team) |
| `meeting_attendees` | PK(meeting_id, user_id), joined_at |
| `meeting_ratings` | PK(meeting_id, user_id), rating SMALLINT CHECK 1..10, rated_at; FK (meeting_id, user_id) → meeting_attendees |
| `app_clock` | app_now PK, real_anchor |

Bonus migration `0002` (Phase 7): `issues.source_rock_id`, `issues.source_todo_id`, CHECK at most one source, one partial unique index per source kind; `audit_events`.

### 2.6 Make it an Issue without duplicates
`INSERT … ON CONFLICT (source_measurable_id, source_week_start) WHERE solved_at IS NULL DO NOTHING RETURNING *`. If nothing comes back, `SELECT` the open one (retry once if it was solved in between). Response is `201` when created and `200` with the existing Issue otherwise. The server re-checks the cell is off track (422 otherwise). The partial unique index does the work, so it holds across processes with no app locks.

### 2.7 Meetings, real time and recovery
- **State lives in Postgres** (`meetings` row + attendees + ratings), not in a process. The server owns the timer: it stores `current_section` and `section_started_at` and sends `server_now`. Clients compute their clock offset and tick locally. Over-run sections show "+m:ss over" and never auto-advance.
- **Transport: SSE for server→client, plain REST for commands.** `GET /api/teams/{id}/events` (one stream per open team/meeting page). Every mutation runs `pg_notify('team_events', {team_id, kind, …})` **inside its transaction**, so events fire only after commit. Each API process runs one `LISTEN` connection (asyncpg, auto-reconnect) and fans out to its SSE subscribers.
- Events: `hello` (full meeting state + server_now, on every connect), `meeting` (full state after start/join/advance/rate/end), `invalidate` (`["scorecard","issues","todos","rocks"]`) → TanStack Query refetch. Heartbeat comment every 15 s.
- Recovery: EventSource auto-reconnects. On every (re)open the client invalidates all team queries and gets `hello`. Late joiners and refreshes (facilitator included) rebuild from the DB. Facilitator identity is a user id, not a connection, so no handoff logic is needed.
- Why not WebSockets: one-way push is all we need. Commands reuse the same authorised REST endpoints as the Team page (one authz path), SSE reconnects for free, and it passes through Caddy without extra configuration.
- Summary freezing: on `end`, compute the summary (statuses of the last closed week at `started_at`, Issues solved and To-Dos created in `[started_at, ended_at]`, attendees, rating) and store it in `meetings.summary` JSONB. Reads return the snapshot, so later score edits can't change history. The seed freezes mt1/mt2 the same way.

### 2.8 API conventions
JSON snake_case, timestamps ISO-8601 UTC with `Z`, dates `YYYY-MM-DD`, numbers as JSON numbers. Error envelope `{"error":{"code","message","details?"}}` (401 unauthenticated, 403 forbidden, 404 not_found, 409 conflict, 412 precondition_failed, 422 validation_error). Pydantic models use `extra="forbid"`, trimmed strings, bounded ints, no NaN/Inf. Team responses include a `context` block `{now, today, current_week, last_closed_week, current_quarter, timezone}` so the browser never does week math.

### 2.9 Endpoint surface (all under `/api`)
| Method & path | Who | Notes |
|---|---|---|
| `GET /auth/users` | public | seeded users for the switcher |
| `POST /auth/login`, `POST /auth/logout`, `GET /me` | — / any | `me` includes accessible teams |
| `GET /teams/{t}` | reader | team, members (role), eligible owners, context |
| `GET /teams/{t}/scorecard` | reader | 13 weeks; each cell `{week_start, value, status, open_issue_id}` |
| `PUT /teams/{t}/measurables/{m}/scores/{week}` | writer | `{value: number\|null}` (null deletes). Last save wins; optional `If-Match: <version>` → 412 (bonus). Monday-only, no future weeks |
| `POST /teams/{t}/measurables/{m}/scores/{week}/issue` | writer | Make it an Issue, 201/200 |
| `GET /teams/{t}/issues?status=open\|solved` | reader | open in Issue order; solved by solved_at desc |
| `POST /teams/{t}/issues` | writer | `{title, priority?}`, owner = caller |
| `PATCH /teams/{t}/issues/{i}` | writer | `{priority: 1..5\|null}` (+ If-Match bonus) |
| `POST /teams/{t}/issues/{i}/solve` | writer | `{resolution_note}` required |
| `POST /teams/{t}/issues/{i}/todos` | writer | `{title, owner_id}`; due = today + 7 |
| `GET /teams/{t}/todos?status=open\|done\|all` | reader | overdue flag, source issue, plus last-closed-week completion |
| `PATCH /teams/{t}/todos/{td}` | writer | `{done: bool}` |
| `GET /teams/{t}/rocks` | reader | current quarter, computed status/progress, milestones |
| `GET /teams/{t}/meetings/active` | reader | state or `null` |
| `POST /teams/{t}/meetings` | writer | start (caller = facilitator, auto-joins); 409 + active id if one exists |
| `GET /teams/{t}/meetings/{mt}` | reader | live state |
| `POST /teams/{t}/meetings/{mt}/join` | reader | observers may join |
| `POST /teams/{t}/meetings/{mt}/advance` | facilitator | scorecard → ids → conclude |
| `PUT /teams/{t}/meetings/{mt}/rating` | attending writer | only in conclude, 1..10, changeable until end |
| `POST /teams/{t}/meetings/{mt}/end` | facilitator | any time; freezes summary (an admin override was tried in Phase 6 and reverted in Phase 8: the brief says only the facilitator ends it) |
| `GET /teams/{t}/meetings/{mt}/summary` | reader | ended meetings (incl. seeded mt1, mt2) |
| `GET /teams/{t}/events` | reader | SSE |

### 2.10 Rules report
`python -m app.cli rules-report` (wrapped by `make rules-report`, honours `APP_NOW`). By default it opens one transaction, `TRUNCATE`s everything, re-seeds, computes the report with `FixedClock(APP_NOW)` through the **same** loaders and `domain.rules` the API uses, prints the JSON, then **rolls back**. So it always reflects a freshly seeded database without touching live data. `--live` computes against current data instead.

---

## 3. Frontend design

**Who decides:** UI and library decisions are made here and in the specs, never by workers. Phase 3 and 4 specs include ASCII wireframes, every state (loading, empty, error, read-only) and the interaction rules from `emil-design-eng`; you approve the wireframes before a worker builds them.

**Library picks**, checked against `pick-ui-library` (Emil Kowalski's curated list):
| Need | Pick | On the curated list? |
|---|---|---|
| Accessible primitives (dialog, menu, select, popover) | **Base UI**, via shadcn's `base-nova` preset | ✓ |
| Toasts | **Sonner** | ✓ |
| Conditional classes / component variants | shadcn's **`cn`** package (shadcn 4.x default; a drop-in for clsx + tailwind-merge) / **cva** | ✓ (clsx-equivalent, kept per the skill's "don't churn an installed equivalent") |
| Motion | Plain CSS transitions; **motion** only if we need enter/exit or layout animation | ✓ |
| Animated numbers (completion %, live rating average) | **NumberFlow**, optional in Phase 4, never on the ticking timer (high-frequency surface) | ✓ |
| Shared client state | React state; **zustand** only if state must be shared across distant components (e.g. live-connection status) | ✓ |
| Theme switching | none (light only), so no next-themes | ✓ |
| Server state, caching, refetch on events | **TanStack Query** | ✗, own pick (list doesn't cover it) |
| Forms and validation | **react-hook-form + zod** | ✗, own pick |
| Typed API client | **openapi-typescript + openapi-fetch** | ✗, own pick |
| Icons | **lucide** (shadcn default) | ✗, own pick |

Not needed: cmdk, Vaul, input-otp, charts, dnd kit, Virtuoso (lists are tiny).

- Routes: `/login` · `/teams/[teamId]` (Team page) · `/teams/[teamId]/meeting` (active meeting) · `/teams/[teamId]/meetings/[meetingId]` (summary). `src/proxy.ts` (Next 16's middleware) redirects to `/login` when there is no session cookie. Real authorization is server-side.
- Shell: header with team switcher (my teams; all for admins), user menu "Switch user", a live "Meeting in progress → Join" banner.
- Shared sections (built once, reused in the meeting): `ScorecardSection` (sticky measurable column; 13 week columns oldest→newest; last closed week highlighted; cell = value + status icon and colour, not colour alone; click to edit, Enter saves, Esc cancels; optimistic update; off-track cell menu "Make it an Issue" or "Open Issue i5"), `IssuesSection` (Open/Solved tabs; priority select; New Issue dialog; Solve dialog with required note; Add To-Do dialog with owner select and "due Nov 18" preview), `TodosSection` (checkbox done/undo, overdue badge, due date, owner, done time, source issue chip; header shows "Last week 9/10 · 90 % ✓ target 90 %"), `RocksSection` (accordion; status badge; progress bar; milestones with due/done).
- Meeting page, built for use under time pressure: left rail agenda (Scorecard 5 · IDS 60 · Conclude 10) with the active section's large timer (normal → amber in the last minute → red "+2:13 over"), attendees with role badges and a facilitator mark, and a primary facilitator button "Next: IDS →" / "End meeting" (with confirmation). Main area renders the section: Scorecard (focused on the last closed week), IDS (IssuesSection + Add To-Do), Conclude (To-Dos created this meeting, 1–10 rating buttons, ratings list, live average). Non-facilitators see "Facilitated by Blake". When the meeting ends, everyone is routed to the summary. A connection indicator shows Live / Reconnecting.
- State: TanStack Query keys `['team', teamId, resource, …]`. `useTeamEvents(teamId)` is mounted in the team layout: `invalidate` → `invalidateQueries`, `meeting`/`hello` → `setQueryData`, `open` → invalidate all. Forms use RHF + zod mirroring the API limits. All times are formatted with `Intl.DateTimeFormat` in the company TZ from `context`.
- Observers: actions are hidden or disabled in the UI, and the server enforces it anyway.

---

## 4. Testing strategy

| Layer | What | Clock and fixtures |
|---|---|---|
| Unit (`api/tests/unit`) | `timeutil` (week of instant, today, quarter, last closed week); DST cases: the fall-back week of 2026-10-26 is **169 h** (`05:00Z → 06:00Z`), the spring-forward week of 2027-03-08 is **167 h** (`06:00Z → 05:00Z`), and t11's `05:30Z` lands on Sun 23:30 CST, not Monday; every 2.6 rule with boundaries; overdue; rounding helpers | Pure functions, explicit `now` |
| Golden (`api/tests/golden`) | Rules report at default `APP_NOW` == hand-computed `rules_report_2026-11-11.json` (Appendix A); spot checks at `2026-11-09T05:59:59Z` / `06:00:00Z` (week flip) and `2026-11-18T15:00Z` | Real DB, fresh seed |
| DB integrity (`api/tests/db`) | Raw SQL inserts rejected: priority 6, rating 11, NaN score, Tuesday week_start, second open Issue for same source, second active meeting, observer owner, cross-team To-Do→Issue link, solved without note | Real Postgres |
| API (`api/tests/api`) | Authz matrix (admin / member / other-team member / observer × every route); Team Member reading another team → 403; Observer write → 403; **20 concurrent Make-it-an-Issue → one Issue, one 201**; concurrent meeting start → one; facilitator-only advance/end; rating rules; validation 422s; seeded summaries; timer over-time with `FixedClock.advance` | httpx AsyncClient on the ASGI app; `FixedClock` dependency override; per-test TRUNCATE + reseed (needed because concurrency tests use separate connections) |
| E2E (`e2e/`) | One test, two isolated browser contexts: u2 starts, u3 joins; facilitator advances Scorecard→IDS→Conclude and the second browser follows (asserted ≤ 3 s); both rate; end; both see the summary. `trace: 'retain-on-failure'` | Fresh stack on tmpfs Postgres, default `APP_NOW` |

One command: `make test` → `scripts/test.sh` → docker compose project `l10-test`: api tests, then the full stack + Playwright, then teardown. `make test-local` runs the API tests against WSL Postgres for fast iteration. Failure artifact: a real failure's `trace.zip` if we hit one, otherwise a deliberate `E2E_DEMO_FAILURE=1` run, committed to `docs/artifacts/` with instructions (`npx playwright show-trace …`).

---

## 5. Execution steps

Git: each phase runs on a `phase-N-<slug>` branch with small, frequent commits (one per reviewed worker result, fix batch or doc update). The branch is merged to `main` with `--no-ff` when you approve the phase, then pushed. Fleet branches (`fleet/<slug>`) merge into the phase branch.

Per-step protocol (from CLAUDE.md): clean tree and commit → write `specs/<step>.md` → run the worker in the background → review every hunk against the spec (scope creep, weakened tests, swallowed errors, hard-coding) → **run the tests myself** → fix small things, re-delegate big misses (two failed rounds → I do it) → commit → report to you.

Learning track (you're new to FastAPI and frontend): code stays plain and idiomatic, with no clever abstractions you'd struggle to explain. Every phase report ends with a short "how it works" section in plain language: what each new file does, how a request flows through it, and which questions an interviewer might ask. These add up to `notes/study-guide.md` (gitignored, for your call prep).

### Phase 0: Setup  *(~20 min)*
- **0.1 YOU**: enable Docker Desktop WSL integration. ✅ Done (Docker 29.8, Compose v5.5 reachable from WSL).
- **0.1b ME**: ✅ Emil Kowalski's UI skills installed in `.claude/skills/` (web skills only). Frontend specs name the ones to use: `emil-design-eng`, `animate`, `ask-sonner`, `pick-ui-library`. My UI reviews run `review-animations` and `break-ui`.
- **0.2 ME**: `git init`; `.gitignore` (node_modules, .venv, .next, `challenge-resources/`, `*:Zone.Identifier`, test-results); copy `seed.json` → `api/seed/seed.json`; commit plan and seed.
- **0.3 ME**: create GitHub repo `mohsinian/yet-another-EOS` **private** for now (public at submission), push.
- Done when: clean tree, first commit pushed.

### Phase 1: Foundations and the full Docker stack  *(1.1 and 1.2 run in parallel via glm-fleet while I do 1.3)*
- **1.0 ME: Shared ground, committed before the fleet starts.** `compose.yaml` (project `yet-another-eos`: `db`, `api`, `web`, `edge`), `Caddyfile`, `Makefile`, `.env.example`. The auth/health **API contract** `api/openapi.json`, hand-written and contract-first, so the web worker can generate types before the backend exists. Package skeleton (`api/app/__init__.py`, `api/app/domain/__init__.py`). Specs `specs/phase-1a-backend-foundation.md` and `specs/phase-1b-web-foundation.md`. Start the `db` container (published on `127.0.0.1:5433`) for workers' tests.
- **1.1 GLM `backend-foundation`.** `api/` uv project; `config.py`; `clock.py` per §2.3; `db.py`; `models.py` per §2.5; Alembic `0001` (checks, partial uniques, composite FKs, ownership triggers, id sequences); `seed.py` (`python -m app.seed` inserts missing rows by id, `--reset` truncates and reloads, sets sequences); `/api/health`; multi-stage `Dockerfile` (`runtime` and `test` targets, non-root); `docker-entrypoint.sh` (migrate + seed, logs to stderr, then exec); pytest infra (per-worktree test DB, migrate once, TRUNCATE + reseed per test, `FixedClock` override); DB integrity, seed and clock tests.
  - Out of scope: `app/domain/`, auth, every route except health, `web/`, compose, Makefile.
- **1.2 GLM `web-foundation`.** Next 16 scaffold in `web/` (TS strict, Tailwind 4, shadcn init plus the component set later phases need), design tokens per D11, QueryClient + Sonner providers, `npm run gen:api` (openapi-typescript from `api/openapi.json`), typed openapi-fetch client with the error envelope, `/login` user switcher, `src/proxy.ts`, app shell (team switcher, user menu), `/teams/[teamId]` placeholder, dev-only rewrites, `Dockerfile` (standalone output, non-root).
  - Out of scope: `api/`, compose, Caddyfile, real team sections.
- **1.3 ME (in parallel): Domain core.** `domain/timeutil.py`, `domain/rules.py`, `domain/report.py` (pure, operating on dataclasses), unit tests with boundary cases for every rule, and `tests/golden/rules_report_2026-11-11.json` from Appendix A, checked by an in-memory seed loader so the test needs no DB.
- **1.4 ME: Integrate the backend.** Review and merge 1.1; DB loaders → domain; the seed freezes mt1/mt2 summaries; `cli.py rules-report` (fresh seed in a rolled-back transaction); golden test against the DB; generate and commit `rules_report.json` (deliverable D3 done).
- **1.5 ME: Auth core.** Implement the contract: session cookie, `/api/auth/*`, `/api/me`, `current_user`/`team_reader`/`team_writer`, error envelope and handlers, JSON-only mutation guard, router stubs so the Phase 2 fleet doesn't collide, tests for 401/403/404 paths. Then export the real `openapi.json` and regenerate the web types.
- **1.6 ME: Stack check.** Review and merge 1.2. `docker compose up --build` → all four containers healthy → `http://localhost:8080` → log in as an admin, a member and an observer → team switcher works → `/api/docs` loads.
- **Done when:** `rules_report.json` equals Appendix A; API tests green; web lint/typecheck/build green; `docker compose up` brings all four containers up healthy and login works end-to-end.

### Phase 2: Team-data and meeting APIs  *(glm-fleet, 2 parallel tasks with disjoint files)*
- **2.1 GLM: Team data API.** Routes and services for team detail, scorecard, scores PUT (version bump; If-Match support), Make it an Issue (§2.6), issues list/create/patch/solve, add To-Do from Issue, todos list/patch, completion, rocks; `pg_notify` invalidations inside transactions; schemas; tests (authz matrix, observer write, cross-team, 20-way concurrency, validation, Make-it-an-Issue on on-track or pending → 422, existing `i5` returned for m1/Nov 2).
- **2.2 GLM: Meetings and real time.** Meeting service (start/join/advance/rate/end, 409 on second active, facilitator-only, rating only in conclude by attending non-observers, summary compute + freeze), `realtime/broker.py` (LISTEN connection, per-team fan-out, reconnect), SSE route (hello, meeting, invalidate, heartbeat); tests (role rules, concurrent start → one, timer over-time via FixedClock, mt1/mt2 summaries equal golden, broker unit test).
- **2.3 ME:** review each branch, run all suites, merge (`--no-ff`), export `openapi.json`, regenerate web types. **Spike:** `curl -N` the SSE stream through Caddy and through Next dev rewrites, then trigger a mutation and confirm the event arrives in under 1 s. If the Next dev proxy buffers, dev talks to the API directly with dev-only CORS.
- **Done when:** all API tests are green, locally and in Docker; SSE events arrive through Caddy in under 1 s.
- **Status 2026-11-24: ✅ built on `phase-2-apis`, waiting for your approval.** GLM's quota was used up, so both tasks ran as Haiku agents in the fleet worktrees from the same specs; I reviewed every file against the spec and re-ran the tests. Review fixes I made: SSE subscriptions could leak if a browser left before the first byte; join/rate now lock the meeting row so nothing lands after the summary is frozen; a rare 401 when the machine clock steps back a second (itsdangerous rejects a cookie signed "in the future"); one shared `assert_error` test helper. The latency check found that the Next.js dev proxy gzip-buffers SSE; `Cache-Control: no-transform` fixed it. Live updates now arrive in a median of 12 ms through Caddy and 15 ms through the dev proxy (target: under 1 s).

### Phase 3: Team page  *(1 GLM task; one worker keeps the four sections consistent)*
- **3.1 GLM:** the four sections per §3 with every action, query hooks per resource, `useTeamEvents`, forms (RHF + zod), loading/empty/error states, observer read-only, company-TZ formatting, toasts on errors (403/409/412 messages).
  The spec tells the worker to follow the installed `emil-design-eng` skill for interaction polish and `ask-sonner` for toasts.
  Polish backlog from Phase 1 screenshots: on `/login` the role badges don't line up in a column (team names vary in width); use a fixed-width team column or put team names under the user's name.
- **3.2 ME:** drive the real app as u1 (admin), u2 (member of two teams), u5 (observer), u6 (sales). Check the journey's "before the meeting" steps, two browsers for live invalidation, and fix the UX. Run `break-ui` on the Scorecard and Issues (long titles, empty lists, huge values) and `review-animations` on whatever motion exists.

- **Status 2026-11-25: ✅ built on `phase-3-team-page`, waiting for your look in the browser.** Three GLM tasks (data layer, then Scorecard + Rocks and Issues + To-Dos in parallel; glm-5.4 was overloaded so glm-5.3-flash ran all three). Before the UI started I added the shared section frame, the live-change highlight and the page frame myself. Review fixes: the invalid-score bubble never appeared and was clipped at the edge; "Use mine" showed the old priority; denser Issue rows; all 13 weeks fit at 1440 px. Checked in two browsers with Playwright (Docker image, since WSL lacks Chromium's libraries): a score typed in one browser shows in the other in 190 ms, a new Issue in 138 ms. Found on the way: the API container was 27 h old (missing the `no-transform` fix), so the Next dev proxy gzip-buffered SSE; rebuilt.

### Phase 4: Meeting page
- **4.1 GLM:** meeting route per §3 (start/join, agenda + server-time timer with offset, attendees, facilitator controls, section rendering reusing Phase 3 components, Conclude with new To-Dos and ratings, end → summary page, banner on the Team page, connection indicator).
- **4.2 ME:** two browsers plus a refresh/reconnect test (kill and restart the API mid-meeting, so state comes back from the DB); latency check; readability pass (font sizes, contrast, the over-time state).

- **Status 2026-11-26: ✅ built on `phase-4-meeting` (stacked on Phase 3), live at :8080 for your look.** I wrote the data layer and the server-timed clock myself (`lib/queries/meetings.ts`, `lib/meeting-clock.ts`, 19 unit tests; the browser estimates the server's clock as `server_now` + time passed locally, so a wrong laptop clock doesn't matter) and the route: one URL per meeting, live while it runs, the summary once it ends. Two GLM tasks in parallel built the room and the summary + Team page banner. Three-browser run on a throwaway stack (`eos-qa`, :8081): advance reaches the others in 63–65 ms, end → summary in 236 ms, a refresh and an API restart mid-meeting both come back in the right section with ratings intact. Review fixes: duplicate `h2`s in the meeting (reused cards now drop to `h3`), the "End meeting" icon looked like a checkbox, timer label "0 minutes", summary time range.
- Found while you reviewed Phase 3: opening the header menus crashed the app (Base UI menu label outside its group; fixed on `phase-3-team-page`). Added error boundaries (`app/error.tsx`, `app/teams/[teamId]/error.tsx`, `app/global-error.tsx`), so a crash now shows "Something went wrong" with Try again instead of a blank page.

### Phase 5: E2E and one-command tests
- **5.1 GLM:** `e2e/` Playwright project and the two-browser test (§4) — it switches teams through the header menu (the Phase 3 crash went unnoticed because nothing opened it), `compose.test.yaml` (tmpfs Postgres, api-tests service, app stack, e2e service), `scripts/test.sh` + `make test` (exit code reflects all suites; always tears down; copies `playwright-report` and traces out).
- **5.2 ME:** run `make test` from a fresh clone; commit a failure trace to `docs/artifacts/`; write `docs/testing.md` (fixture and clock strategy).

- **Status 2026-11-26: ✅ built on `phase-5-tests` (stacked on Phase 4).** `make test` runs three suites in the compose project `l10-test` (in-memory Postgres, no published ports, so it runs beside the dev stack): pytest (285), web lint + types + vitest (60), and the two-browser Playwright test (≈ 4 s). Green from a fresh clone in 1:47. One GLM task built it; its sandbox couldn't run compose, so my first real runs found three bugs: unquoted `APP_NOW` was read by YAML as a timestamp, Playwright can't delete a mount point used as its output dir, and a `status` region has no accessible name from its text. `E2E_DEMO_FAILURE=1 make test` produced the committed two-browser trace (`docs/artifacts/`); `docs/testing.md` has the fixture and clock strategy.

### Phase 6: Hardening  *(ME)*
- `/code-review xhigh` on the whole repo; `/security-review`; fix findings.
- Clean-clone check: `git clone` → `docker compose up` → full journey → `make test` → `make rules-report | diff - rules_report.json` → `APP_NOW` variants (week flip, Nov 18, 2027-01-05).
- Check: no `func.now()` / `datetime.now()` outside `clock.py` (grep), no float rounding in rules, Decimal JSON output.

- **Status 2026-11-28: in progress on `phase-6-hardening` (stacked on Phase 5).** A high-effort code review of everything since `main` raised 8 findings; I checked each against the code. Fixed, each with a test: (1) the seed now loads only into an empty database, because rerunning it on every API start put back a score a user had cleared; (2) writes from another origin are refused by `Sec-Fetch-Site` even without a body, since SameSite=Lax still sends the cookie from another localhost port; (3) an admin can end a meeting whose facilitator has left (otherwise the team could never meet again) — **reverted in Phase 8**: the brief says only the facilitator ends a meeting, so this is now a README known limitation; (4) solving an Issue or ticking a To-Do created after `APP_NOW` is a clear 409, not "the database rejected this change"; (5) a refetch can no longer replace a newer meeting state the stream delivered while it was in flight; (6) meeting command responses are stamped after the row lock, so a request that waited isn't dropped as "older". Not changed: the SSE "reconnects forever on 403" finding was wrong (the stream switches off when the team request fails); the committed `.claude/settings.json` allowlist is the user's call. `make test` green: 295 API, 62 web, E2E. Checked live on a throwaway stack: admin end in two browsers, a bodiless POST from another localhost port → 403 (the same request from the app → 201), a cleared score survives an API restart.
- **Status 2026-11-28, part 2: ✅ Phase 6 checks done.** Security review (whole branch against `main`, every route's access dependency and team scoping, SSE scoping, cookie signing, SQL, error output, web redirects and HTML): no finding reached the 0.8 confidence bar. Fresh clone of `phase-6-hardening`: `make test` green in 1:54 (295 API, 62 web, E2E); the app came up in its own compose project; `make rules-report | diff - rules_report.json` is empty; the report runs at the week flip (05:59:59Z keeps week Nov 2, 06:00:00Z makes Nov 9 the pending week), Nov 18 and 2027-01-05 (no Rocks in Q1 2027, unscored closed weeks off track). At 2027-01-05 the UI showed "Q1 2027 · No Rocks this quarter" and ran a whole meeting to its summary without errors. Grep: the only real-clock read outside `clock.py` is session expiry (`auth.py`, real time on purpose); the rules round with `Decimal` half-up and convert to float only for JSON output; the browser uses its own clock only for time elapsed since a state arrived.

### Phase 7: Bonus  *(time-boxed, in this order, only if Phases 0–6 are green)*
1. Lost-update protection for scores and Issue priority (If-Match → 412 + UI "changed by someone else, reload"). Cheap, because the version columns already exist.
2. Note on supporting 1,000 companies (doc only: tenant id on every table + RLS, pooled connections, NOTIFY → Redis/NATS fan-out, SSE fan-out tier, read models, per-tenant TZ already modelled).
3. Make it an Issue from an off-track Rock / overdue To-Do (migration 0002, the same ON CONFLICT pattern, concurrency test).
4. Audit trail (`audit_events` written in the same transaction by services; admin-only read endpoint).

- **Status 2026-11-28: ✅ built on `phase-7-bonus`.** All four bonus items: lost-update protection (Phase 3); the 1,000-companies design note (`docs/scaling.md`, labelled as not built); Make it an Issue from an off-track Rock or an overdue To-Do (spec 7a: migration 0002, one partial unique index per source kind, one shared ON CONFLICT helper for all three sources, 20-concurrent-request tests); the audit trail (spec 7b: migration 0003, append-only `audit_events` written in the same transaction as each change, admin-only `GET …/audit`, a live Activity page). Two GLM tasks, each reviewed hunk by hunk, tested (`make test`: 338 API, 64 web, E2E) and checked in two browsers on a throwaway stack (two people clicking the same To-Do → one Issue; Activity updates in ~30 ms; a Team Member gets 403). `.claude/settings.json` is no longer tracked (local tool permissions).

### Phase 8: Docs and delivery
- **ME:** `README.md` (≤ 2 pages), `DECISIONS.md` (1 page), `docs/api.md`, and a video script (≤ 7 min: 30 s intro → journey in two browsers → rules report → decisions → limitations).
- **YOU:** record the video (Loom or unlisted YouTube); make the repo public; open every link in a private window; reply to the email.

---

## 6. Risks and mitigations
| Risk | Mitigation |
|---|---|
| Docker not reachable in WSL | 0.1; until then develop against WSL Postgres; compose verification waits for it |
| DST / rounding bugs cost rule points | Hand-computed golden (Appendix A), Decimal, DST unit tests, a report at several `APP_NOW`s |
| SSE buffered by a proxy | Caddy edge, `X-Accel-Buffering: no`, heartbeat, the 2.4 spike before any UI depends on it |
| GLM output quality / Next 16 API drift (`proxy.ts`, async `params`) | Precise specs naming versions and gotchas, review every hunk, run tests myself, two-strike rule |
| Fleet merge conflicts | Router and schema stubs created in 1.4 so tasks touch disjoint files; conflicts mean the split was wrong |
| Scope creep vs the 10–14 h budget | Cut list: bonus → presence indicators → UI polish. The core journey and tests are never cut |

## 7. Assumptions (go into the README)
1. Admins are implicit members of every team: they can read/write, own items and appear in owner pickers there.
2. The report's `rocks` lists the **current quarter's** Rocks (like the Team page). At a 2027-Q1 `APP_NOW` it is `{}`.
3. `APP_NOW` is assumed to be ≥ the seed's "now". Seeded `done_at`/`solved_at` are facts, not compared with `now`.
4. A meeting reviews the last closed week at its `started_at`. "Issues solved / To-Dos created during the meeting" means timestamps in `[started_at, ended_at]` for that team, the same rule for seeded and live meetings.
5. Make it an Issue title: `"{Measurable}, week of {Mon D}"` (matches the seed, e.g. "New deals closed, week of Nov 2"). Priority starts empty.
6. Scores can be edited for any past or current week (Monday-aligned), never future weeks. Clearing a cell deletes the score.
7. Solved Issues can't be reopened. To-Dos can be added to open Issues (and in the solve dialog).
8. Attendees = users who joined. Observers can join but not rate or facilitate.
9. The app clock ticks from `APP_NOW` (anchored in the DB); tests and the report use a frozen clock.

## 8. Decisions

**Resolved 2026-11-24: all defaults (★).** D7 was dropped (the brief fixes the stack).

### Decide these: they cost points or you'll defend them on the call
| # | Decision | Options | Why it matters |
|---|---|---|---|
| D1 | Which Rocks the rules report lists | **A ★** current quarter only (same as Team page) · **B** every Rock of the team | Only differs if they run the report outside 2026-Q4. "A quarter is a calendar quarter" is listed as a business rule, which only matters if something is filtered by quarter. That's why A |
| D2 | What Admins can do in teams they aren't seeded into (u1 is only in Leadership) | **A ★** admins are implicit members of every team: can own To-Dos/Issues there, appear in owner pickers, can facilitate · **B** admins can read/write every team but only own items where they're members | Spec: "Admin: everything a Team Member can, in every team". It shapes the owner dropdown and the DB ownership trigger |
| D3 | Real-time transport | **A ★** SSE (server→browser) + REST commands + Postgres LISTEN/NOTIFY · **B** WebSockets · **C** 1 s polling | The biggest design choice you'll present. A: one authz path, free reconnects, events only after commit, works across API processes. B: two-way, but needs its own auth and message protocol. C: simplest, weakest story |
| D4 | App clock | **A ★** starts at `APP_NOW` and ticks in real time (anchored in DB so restarts continue) · **B** frozen at `APP_NOW`; the meeting timer uses a separate real stopwatch | A keeps created/solved timestamps distinct and ordered, so "solved during the meeting" works by time. B makes every new record share one timestamp, so it needs explicit meeting links and tie-breakers |
| D5 | What goes in the public repo | **A ★** include `CLAUDE.md`, `.claude/` (the MIT skills, with licence), `specs/`, `docs/PLAN.md` · **B** keep them out and only describe the workflow in the README | The role is "AI-first", and the README must say which AI tools were used where. A shows it instead of claiming it |
| D6 | Bonus scope for this deadline | **A ★** always lost-update protection + the 1,000-companies note; Rock/To-Do Issue sources + audit trail only if Phase 6 is green by Fri · **B** core only · **C** all four regardless | Bonus counts "only if the core is solid" |

### Defaults I'll take unless you object
| # | Decision | Default ★ | Alternative |
|---|---|---|---|
| D8 | Times shown in the UI | Company time (Chicago), labelled "CT" | Viewer's local time |
| D9 | Single origin in Docker | Caddy container (`localhost:8080`) in front of web + api; safest for SSE | Next.js rewrites only (one fewer container) |
| D10 | Facilitator navigation | Forward-only "Next section" + "End meeting" (spec wording: "advances") | Also allow going back / jumping to a section |
| D11 | Look and feel | Calm, dense, neutral (Linear-like) with one accent colour; light theme only | Ninety-like branding; add dark mode |
| D12 | Login | Pick-a-seeded-user screen, no passwords (spec allows it) | Email + shared demo password |

## 9. Schedule (your time, UTC+6)
| Day | Target |
|---|---|
| Mon 23 | Phase 0 ✅ |
| Tue 24 | Phase 1 ✅ (awaiting your review), Phase 2 ✅ built overnight (awaiting your review) |
| Wed 25 | Phase 3 ✅ built (awaiting your look in the browser), start Phase 4 (Meeting page) |
| Thu 26 | Phase 4 ✅ built (live at :8080 for your look); Phase 5 ✅ `make test` green; Phase 6 (hardening) next |
| Fri 27 | Phase 7 (bonus, time-boxed), Phase 8 docs |
| Sat 28 | Buffer, you record the video, submit Saturday evening (hard stop Sun 10:59 your time) |

---

## Appendix A: hand-computed expected rules report at `2026-11-11T15:00:00Z`

Weeks: `08-17 08-24 08-31 09-07 09-14 09-21 09-28 10-05 10-12 10-19 10-26 11-02 11-09`. `O` on_track, `X` off_track, `P` pending.

**team_lead**
| | 08-17 | 08-24 | 08-31 | 09-07 | 09-14 | 09-21 | 09-28 | 10-05 | 10-12 | 10-19 | 10-26 | 11-02 | 11-09 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| m1 ≥10 | O | O | X | O | O | O | O | X | O | O | X | X | P |
| m2 ≤3.0 | O | O | X | O | O | O | O | X | O | O | O | O | P |
| m3 2–4 | O | O | O | X | X | O | O | O | X | O | O | X | P |
| m4 =1 | O | O | X | O | O | X | O | O | O | O | X | O | P |
| m5 ≥500 | O | X | O | O | O | O | X | O | O | X (no score) | O | X (no score) | O (520) |

- todo_completion: all `null` except `09-14 {2,2,100,true}` (t1, t2), `10-26 {3,2,67,false}` (t10 ✓, t11 ✓ DST, t12 ✗), `11-02 {10,9,90,true}` (t28 ✓ 23:59, t29 ✗ 00:01), `11-09 {3,0,0,false}` (t30, t31, t32).
- overdue_todos: `["t12","t31"]` (t30 due today is not overdue).
- rocks: r1 on_track 33 · r2 off_track 13 (ms5 past due) · r3 complete 100 · r4 off_track 0 · r5 on_track 0.
- issue_order: `["i2","i1","i5","i3","i4"]`.
- meetings: **mt1** week `2026-10-19`, {m1 O, m2 O, m3 O, m4 O, m5 X}, solved `["i7"]`, todos `["t20"]`, attendees u1–u5, rating **8.0** · **mt2** week `2026-10-26`, {m1 X, m2 O, m3 O, m4 X, m5 O}, solved `["i6"]`, todos `["t30"]`, attendees u1–u5, rating **8.3**.

**team_sales**: m6 ≥50 → O X O O O X O O X O O X P · todo_completion only `11-09 {1,0,0,false}` (t40) · overdue `[]` · rocks r6 on_track 0 · issue_order `["i8"]` · meetings `{}`.

**team_ops**: m7 ≤2 → O X O O O X O O X O O O P · todo_completion only `11-02 {1,1,100,true}` (t41) · overdue `[]` · rocks r7 on_track 0 · issue_order `["i9"]` · meetings `{}`.
