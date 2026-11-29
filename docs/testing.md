# Testing

## One command

```sh
make test
```

Needs only Docker. It builds the images, runs every suite, prints one PASS/FAIL line per suite, tears everything down and exits non-zero if any suite failed. It runs in its own compose project (`l10-test`) with Postgres in memory and no published ports, so it can run while `docker compose up` is serving the app, and it never touches that app's data. Takes about 1½ minutes once the images are cached (the two-browser test itself runs in about 4 s); the first run also pulls the Playwright image, a few GB.

| Suite | What it proves | Where |
|---|---|---|
| Rules (unit) | Every rule in brief §2.6 with its boundary cases: goal boundaries are on track; closed week with no score → off track, current week → pending; exactly 90 % meets target, and the target compares the exact ratio, not the rounded percent; done Sun 23:59 counts, Mon 00:01 doesn't; week bounds across both DST switches; milestone due today isn't past due; Complete wins over a past-due milestone; issue order (priority, then oldest, no priority last); rating 8.25 → 8.3 (half up, `Decimal`) | `api/tests/unit/test_rules.py`, `test_timeutil.py` |
| Rules report (golden) | The report at the default `APP_NOW` equals a hand-computed answer, plus spot checks one second before and at the week flip, a week later, and next quarter | `api/tests/unit/test_report_golden.py`, `api/tests/golden/` |
| Database integrity | Postgres itself rejects bad rows: priority 6, rating 11, a NaN score, a Tuesday `week_start`, a second open Issue for the same cell, a second active meeting, an Issue owned by someone outside the team, a To-Do linked to another team's Issue, a solved Issue without a note, a blank title | `api/tests/db/` |
| API and authorization | Every team-data and meeting route as signed out (401), another team's member (403) and Observer (reads and joins allowed, writes 403), plus Admin success on every team-data change; a write from another site → 403, facilitator-only advance and end, rating rules, 422 validation; **20 concurrent "Make it an Issue" requests → one Issue (one 201, the rest 200 with the same id)**; concurrent meeting starts → one meeting | `api/tests/api/` |
| Real time | A real uvicorn server and a real Postgres `LISTEN`: a change commits → `NOTIFY` → the SSE stream delivers it; no event for a rolled-back transaction; streams don't hold DB connections | `api/tests/realtime/`, `api/tests/db/test_events_publish.py` |
| Web unit | Date formatting in company time across DST, the meeting timer with a browser clock a day off, meeting states arriving out of order | `web/src/**/*.test.ts` (vitest), plus lint and type-check |
| End-to-end | Two browsers: both sign in through the UI, A switches teams through the header menu, starts the meeting, B joins from the Team page banner; A advances Scorecard → IDS → Conclude and B follows **within 3 s** (asserted); both rate, B sees the server's average; A ends it and both land on the summary | `e2e/tests/meeting.spec.ts` (Playwright) |

## Fixtures: the seed is the only fixture

- `api/seed/seed.json` is loaded by the same `apply_seed()` the app uses at startup. Tests never build their own world; a test that needs a different situation changes the seeded rows it cares about.
- **API tests:** each run drops and recreates a dedicated database (`eos_test`, or `eos_test_<checkout hash>` locally, never the app's), migrates it with Alembic exactly like production, and **re-seeds before every test**. Re-seeding rather than rolling back a transaction is deliberate: the concurrency tests use separate connections, which a per-test transaction couldn't isolate.
- **End-to-end:** a fresh stack on in-memory Postgres; the API's entrypoint migrates and seeds, so the test starts from exactly the seed state.

## Clock: one source of "now", fixed in tests

- Business time never comes from the system clock or `now()` in SQL. `app/clock.py` is the only place that reads the real clock.
- **Rules and golden tests** call pure functions with an explicit `now`.
- **API tests** inject `FixedClock(2026-11-11T15:00:00Z)`, the brief's `APP_NOW`, and move it by hand where time matters (`clock.advance(minutes=6)` pushes the Scorecard section over time).
- **End-to-end and the running app** use `AnchoredClock`: it starts at `APP_NOW` and ticks in real time, so the meeting timer moves. Its anchor is stored in Postgres, so an API restart doesn't rewind time.
- **The browser** never compares its own clock with server times: it estimates the server's clock as `server_now` + time passed locally (tested with a browser clock a day off).

## Failure artifact

`docs/artifacts/e2e-follow-failure-trace.zip` is a real Playwright trace from a deliberately failing run (`E2E_DEMO_FAILURE=1 make test`): browser B is asserted to be in IDS before the facilitator has advanced, so the 3-second follow assertion fails. The trace holds both browsers. Open it with

```sh
cd e2e && npx playwright show-trace ../docs/artifacts/e2e-follow-failure-trace.zip
```

or drop the file on <https://trace.playwright.dev>. It shows each step, the DOM snapshots, the network calls (including the SSE stream) and the failing assertion.

Every failing E2E run leaves the same kind of evidence in `e2e/out/test-results/` (trace, video, screenshots) and an HTML report in `e2e/out/playwright-report/`.

## How `make test` is built

`scripts/test.sh` drives the compose project `l10-test` (`compose.test.yaml`): build every image, run `api-tests` (pytest on an `eos_test` database in an in-memory Postgres), run `web-tests` (the web image's `test` stage: lint, types, vitest), start `db`, `api`, `web` and `edge` and wait until they're healthy, then run the `e2e` container (the official Playwright image, as your user, writing to `e2e/out/`). Every suite runs even if an earlier one failed; the script prints one PASS/FAIL line each and always removes the project (`KEEP_STACK=1` keeps it up for debugging).

## Faster loops while developing

| Command | Runs |
|---|---|
| `make api-test` | the API suite against the dev stack's Postgres (its own `eos_test_<hash>` database) |
| `cd web && npm test` | the web unit tests (vitest) |
| `make web-check` | lint, type-check and build the web app |
