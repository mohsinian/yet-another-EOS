# yet-another-EOS

A Level 10 Meeting app in the style of Ninety's EOS edition. Each team gets one page for its weekly Scorecard, Rocks, To-Dos and Issues, and runs its weekly meeting live across browsers.

[Decision record](DECISIONS.md) · [API](docs/api.md) · [Testing](docs/testing.md) · [Supporting 1,000 companies (design note)](docs/scaling.md)

## Run it
Needs Docker with Compose v2.
```sh
docker compose up --build        # first build takes a few minutes
```
Open <http://localhost:8080> and pick a user (no passwords: the brief allows a seeded user switcher). The seed loads on the first start; restarting never reloads it over your changes.

| To try | Sign in as |
|---|---|
| Facilitate a meeting (Leadership) | **Blake Brooks** (Team Member, also on Sales) |
| Join from a second browser (use a private window) | **Casey Cho** (Team Member) |
| Admin: every team, sees the Activity log | **Avery Admin** |
| Read-only | **Ellis Evans** (Observer) |

- **Another date:** `APP_NOW=2026-11-18T15:00:00Z docker compose up`. The app's clock starts at `APP_NOW` (default `2026-11-11T15:00:00Z`) and ticks in real time; `APP_CLOCK=fixed` freezes it. Both can also go in `.env` (see `.env.example`).
- **Back to the seed:** `make reset`.

## Tests
```sh
make test
```
Needs only Docker, takes about two minutes, and runs in its own compose project (in-memory Postgres, no ports), so it can run next to the app. It runs the API suite (pytest: every rule with its boundary cases, a hand-computed golden rules report, database constraints, every route × role, 20 concurrent "Make it an Issue" requests → one Issue, real-time delivery), the web checks (lint, types, unit tests), and one Playwright test with two browsers where the facilitator advances and the second browser must follow within 3 s. It prints PASS/FAIL per suite and exits non-zero if any failed. Fixture and clock strategy, and a committed failure trace: [docs/testing.md](docs/testing.md).

## Rules report
```sh
make rules-report                               # APP_NOW defaults to 2026-11-11T15:00:00Z
make rules-report APP_NOW=2027-01-05T15:00:00Z
```
Without make: `docker compose run --rm -T -e APP_NOW=… api python -m app.cli rules-report`. It reseeds inside one transaction, computes with the same rule code the API uses and a frozen clock, prints the JSON and rolls back, so it always reports a freshly seeded database and never touches the app's data. The output at the default date is committed as [`rules_report.json`](rules_report.json).

## What's in it
- **Team page:** a 13-week Scorecard (type a score, Enter; off-track cells offer **Make it an Issue**), Issues in meeting order (priority, solve with a note, add To-Dos), To-Dos with overdue flags and last week's completion rate, and the quarter's Rocks with computed status and progress. Every change appears in the other browsers within about a second.
- **Level 10 Meeting:** start, join, Scorecard (5 min) → IDS (60 min) → Conclude (10 min) with a server-owned timer, ratings with a live average, and a summary that is frozen when the meeting ends.
- **Bonus:** lost-update protection for scores and Issue priority (a stale save shows the newer value instead of overwriting it); Make it an Issue from an off-track Rock or an overdue To-Do, with the same no-duplicates rule; an **audit trail** (every change is recorded in the same database transaction, the table is append-only, and admins read it live on the team's Activity page); [a design note (not built) on supporting 1,000 companies](docs/scaling.md).
- **Stack:** Next.js 16, TypeScript, shadcn/ui, Tailwind 4, TanStack Query, types generated from the API's OpenAPI · FastAPI, SQLAlchemy 2 (async), Alembic, Pydantic 2 · Postgres 16 · Caddy as the one origin (`/api` → API, the rest → web), so the cookie and the event stream need no CORS.

## Assumptions
1. Admins act as members of every team in their company: they can own items there and facilitate.
2. The rules report's `rocks` lists the current quarter's Rocks, like the Team page (empty at a 2027-Q1 `APP_NOW`).
3. `APP_NOW` is at or after the seed's "now". If it is set earlier, solving an Issue or ticking a To-Do created "later" is refused with a clear message.
4. A meeting reviews the last closed week at its start. "Issues solved / To-Dos created during the meeting" means timestamps between its start and end.
5. Make it an Issue titles: "New deals closed, week of Nov 2" (as in the seed), "<Rock>, off track", "<To-Do>, overdue". Priority starts empty and the owner is the person who clicked.
6. Scores can be entered for the current and past weeks, never future ones. Clearing a cell deletes the score.
7. Solved Issues can't be reopened. Attendees are the people who joined; Observers can join but not rate or facilitate.
8. The facilitator moves forward only (no going back). Sections that run over show "+m:ss over" and never advance by themselves.
9. All times are shown in company time (Central Time).

## Known limitations
- Sign-in is the seeded user switcher. `SESSION_SECRET` has a development default (set your own in `.env`), and sessions can't be revoked before they expire (7 days); an open live stream isn't re-checked after it starts.
- One Postgres serves both the data and the event fan-out (`LISTEN/NOTIFY`). That is right for this size; the design note [docs/scaling.md](docs/scaling.md) covers what would change for 1,000 companies.
- The end-to-end test runs in Chromium only. The layout works on phones, but the Scorecard's pinned columns take much of a small screen.
- Only the facilitator can end a meeting (as the brief says), and a team runs one meeting at a time, so a facilitator who leaves without ending it blocks the team's next meeting until they come back. The fix would be an admin override or a facilitator handoff.
- Out of scope per the brief: editing teams, users, Measurables or Rocks; a meeting history page (an ended meeting's summary is at its own URL).

## How I used AI
- **Claude Code (Claude Opus) as the orchestrator:** turned the brief into [docs/PLAN.md](docs/PLAN.md) (phases, time traps, decisions), wrote a spec for each piece of work ([specs/](specs)), reviewed every diff, ran every test suite itself, debugged, and wrote the docs. It made the UI decisions, using [Emil Kowalski's design-engineering skills](.claude/skills).
- **GLM workers** (Claude Code on Z.ai: GLM-5.4 at first, with GLM-5.3-flash as its automatic fallback from the start, then GLM-5.3-flash only) implemented most code from those specs, in parallel git worktrees (`glm-fleet`), and every result was reviewed and fixed before it merged: see the `fleet(...)` commits and their merges. The orchestrator rules are in [CLAUDE.md](CLAUDE.md).
- **Checks:** Claude subagents ran a whole-repo code review and a security review in Phase 6 (six findings fixed, each with a test), and Playwright scripts drove up to three browsers at once to check live sync, latency and recovery after an API restart.
- I reviewed each phase and approved its merge: `main` has one merge commit per phase.
