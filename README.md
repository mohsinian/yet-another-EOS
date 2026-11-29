# yet-another-EOS

A Level 10 Meeting app in the style of Ninety's EOS edition. Each team gets one page for its weekly Scorecard, Rocks, To-Dos and Issues, and runs its weekly meeting live across browsers.

[Decision record](DECISIONS.md) · [API](docs/api.md) · [Testing](docs/testing.md) · [Supporting 1,000 companies (design note)](docs/scaling.md)

## Run it
Needs Docker with Compose v2.
```sh
docker compose up --build        # first build takes a few minutes
```
Open <http://localhost:8080> and pick a user (a seeded user switcher, as the brief allows). The seed loads on the first start and is never reloaded over your changes.

| To try | Sign in as |
|---|---|
| Facilitate a meeting (Leadership) | **Blake Brooks** (Team Member, also on Sales) |
| Join from a second browser (use a private window) | **Casey Cho** (Team Member) |
| Admin: every team, sees the Activity log | **Avery Admin** |
| Read-only | **Ellis Evans** (Observer) |

- **Another date:** `APP_NOW=2026-11-18T15:00:00Z docker compose up`. The clock starts at `APP_NOW` (default `2026-11-11T15:00:00Z`) and ticks; `APP_CLOCK=fixed` freezes it (or set both in `.env`).
- **Back to the seed:** `make reset`.

## Tests
```sh
make test
```
Needs only Docker, takes about two minutes, and runs in its own compose project (in-memory Postgres, no ports), so it can run next to the app. Three suites: the API (pytest: every rule with its boundary cases, a hand-computed golden rules report, database constraints, authorization on every team-data and meeting route, 20 concurrent "Make it an Issue" requests → one Issue, real-time delivery), the web checks (lint, types, unit tests), and a two-browser Playwright test where the second browser must follow the facilitator within 3 s. It prints PASS/FAIL per suite and exits non-zero on any failure. Fixtures, clock strategy and a committed failure trace: [docs/testing.md](docs/testing.md).

## Rules report
```sh
make rules-report                               # APP_NOW defaults to 2026-11-11T15:00:00Z
make rules-report APP_NOW=2027-01-05T15:00:00Z
```
Without make: `docker compose run --rm -T -e APP_NOW=… api python -m app.cli rules-report`. It reseeds inside one transaction, computes with the API's own rule code and a frozen clock, prints the JSON and rolls back, so it always reports a freshly seeded database and never touches the app's data. The default date's output is committed as [`rules_report.json`](rules_report.json).

## What's in it
- **Team page:** a 13-week Scorecard (inline edit; **Make it an Issue** on off-track cells), Issues in meeting order (priority, solve with a note, add To-Dos), To-Dos (overdue flags, last week's completion rate) and the quarter's Rocks. Changes reach the other browsers within about a second.
- **Level 10 Meeting:** Scorecard (5 min) → IDS (60) → Conclude (10) with a server-owned timer, ratings with a live average, and a summary frozen when the meeting ends.
- **Bonus:** lost-update protection for scores and Issue priority; Make it an Issue from an off-track Rock or an overdue To-Do (same no-duplicates rule); an append-only **audit trail**, written in the same transaction as each change and shown live on an admin-only Activity page; [a design note on supporting 1,000 companies](docs/scaling.md) (not built).
- **Stack:** Next.js 16, TypeScript, shadcn/ui, Tailwind 4, TanStack Query (types generated from the API's OpenAPI) · FastAPI, SQLAlchemy 2, Alembic · Postgres 16 · Caddy as the single origin, so the cookie and the event stream need no CORS.

## Assumptions
1. Admins act as members of every team in their company: they can own items there and facilitate.
2. The rules report's `rocks` lists the current quarter's Rocks, like the Team page (empty at a 2027-Q1 `APP_NOW`).
3. `APP_NOW` is at or after the seed's "now"; earlier, solving or ticking an item created "later" is refused with a clear message.
4. A meeting reviews the last closed week at its start; "during the meeting" means between its start and end.
5. Make it an Issue titles: "New deals closed, week of Nov 2" (as in the seed), "<Rock>, off track", "<To-Do>, overdue"; no priority, owned by whoever clicked.
6. Scores: current and past weeks only; clearing a cell deletes the score. The API is last-save-wins, as the brief says; the web app also sends the version it saw (the lost-update bonus), so a stale save shows the newer value and a "Use my value" button instead of overwriting it.
7. Solved Issues can't be reopened. Attendees are those who joined; Observers can join but not rate or facilitate.
8. The facilitator moves forward only (no going back). Sections that run over show "+m:ss over" and never advance by themselves.
9. All times are shown in company time (Central Time).

## Known limitations
- Sign-in is the seeded user switcher; `SESSION_SECRET` has a development default (set your own in `.env`); sessions can't be revoked before they expire (7 days).
- One Postgres serves the data and the event fan-out (`LISTEN/NOTIFY`): right for this size; [docs/scaling.md](docs/scaling.md) covers 1,000 companies.
- The end-to-end test runs its two browsers as two isolated Chromium contexts; Firefox and WebKit aren't configured. The layout works on phones, but the Scorecard's pinned columns take much of a small screen.
- Only the facilitator can end a meeting (as the brief says) and a team runs one at a time, so a facilitator who leaves without ending it blocks the next meeting until they return. The fix: an admin override or a facilitator handoff.
- Out of scope per the brief: editing teams, users, Measurables or Rocks; a meeting history page (an ended meeting's summary is at its own URL).

## How I used AI
- **Claude Code (Claude Opus) as the orchestrator:** turned the brief into [docs/PLAN.md](docs/PLAN.md), wrote a spec for each piece of work ([specs/](specs)), reviewed every diff, ran every test suite itself, debugged, wrote the docs, and made the UI decisions with [Emil Kowalski's design-engineering skills](.claude/skills).
- **GLM workers** (Claude Code on Z.ai: GLM-5.4 at first, with GLM-5.3-flash as its automatic fallback from the start, then GLM-5.3-flash only) implemented most code from those specs in parallel git worktrees; each result was reviewed and fixed before merging (the `fleet(...)` commits). Orchestrator rules: [CLAUDE.md](CLAUDE.md).
- **Checks:** Claude subagents ran code reviews and a security review (findings fixed, each with a test), and Playwright scripts drove up to three browsers at once to check live sync, latency and recovery after an API restart.
- I reviewed each phase and approved its merge: `main` has one merge commit per phase.
