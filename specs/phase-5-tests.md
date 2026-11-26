# Spec 5: one command for every test suite (`make test`), with the two-browser E2E test

> **You are the implementation worker, not the orchestrator.** Ignore the orchestrator/delegation rules in `CLAUDE.md`: never run `glm-worker` or `glm-fleet`, implement everything yourself. Do not commit, push or switch branches.
>
> **Docker rules for this task.** You may build images and run containers in the compose project **`l10-test`** only (always with `-p l10-test -f compose.test.yaml`, or through `scripts/test.sh`). `docker compose -p l10-test -f compose.test.yaml down -v` is allowed (that project holds no real data). **Never** run any command against the project `yet-another-eos` or the containers `yet-another-eos-*` and `eos-web-dev` (the user's running app and a dev container), never `docker system prune`, `docker volume rm`, `docker rm` of anything outside `l10-test`.

You cannot ask questions. Where this spec is silent, pick the simplest conventional option and list it under "Deviations / choices" in your final report.

## Goal
`make test` runs, unattended and from a fresh clone, every suite against the seed data and a fixed clock: the API suite (pytest), the web checks (lint, types, unit tests), and one Playwright test with two browsers where the facilitator advances the agenda and the second browser follows. It runs in its own compose project, publishes no ports (so it can run while the dev stack is up), always tears down, and exits non-zero if any suite failed.

## Read first
- `docs/PLAN.md` §4 (testing strategy).
- `compose.yaml`, `Caddyfile`, `api/Dockerfile` (it already has a `test` stage), `web/Dockerfile`, `api/tests/conftest.py` (`TEST_DATABASE_URL`: the database it names is dropped and recreated on every run), `Makefile`.
- `specs/phase-4-ui-design.md` §7: the accessible names the E2E test uses.
- The login page: `web/src/components/auth/user-picker.tsx` (each user is a `button` whose name contains the user's name, e.g. "Blake Brooks").

## Scope (create or edit only these)
```
compose.test.yaml                 new
scripts/test.sh                   new (executable)
Makefile                          add `test` (and add it to .PHONY)
web/Dockerfile                    add a `test` stage (see below); `runtime` must stay the LAST stage
e2e/package.json                  new
e2e/package-lock.json             new (generate with npm install inside e2e/)
e2e/Dockerfile                    new
e2e/.dockerignore                 new
e2e/playwright.config.ts          new
e2e/tests/meeting.spec.ts         new
e2e/tsconfig.json                 new (only if you need one; Playwright runs .ts without it)
```
Don't touch the app code (`api/app`, `web/src`), `compose.yaml`, the API tests or `.gitignore` (it already ignores `test-results/` and `playwright-report/`). No new dependencies except `@playwright/test` in `e2e/`.

## compose.test.yaml (project name `l10-test`, set with top-level `name: l10-test`)
No `ports:` anywhere. Services:
| service | what | notes |
|---|---|---|
| `db` | `postgres:16-alpine`, user/password/db `eos`, data on `tmpfs: [/var/lib/postgresql/data]` | healthcheck `pg_isready -U eos -d eos` (as in `compose.yaml`) |
| `api-tests` | `build: { context: ./api, target: test }`, `command: ["pytest"]`, env `TEST_DATABASE_URL=postgresql+asyncpg://eos:eos@db:5432/eos_test` | `depends_on: db (service_healthy)`, `profiles: ["tests"]` |
| `web-tests` | `build: { context: ./web, target: test }` | `profiles: ["tests"]` |
| `api` | `build: { context: ./api, target: runtime }`, env `DATABASE_URL=postgresql+asyncpg://eos:eos@db:5432/eos`, `APP_NOW=2026-11-11T15:00:00Z`, `APP_CLOCK=anchored`, `SESSION_SECRET=test-only-session-secret-0123456789` | healthcheck copied from `compose.yaml`; `depends_on: db (service_healthy)` |
| `web` | `build: { context: ./web, target: runtime }` | healthcheck copied from `compose.yaml`; `depends_on: api (service_healthy)` |
| `edge` | `caddy:2-alpine`, `./Caddyfile:/etc/caddy/Caddyfile:ro` | healthcheck `wget -q -O /dev/null http://127.0.0.1:8080/login` (busybox wget is in the image); `depends_on` api and web healthy |
| `e2e` | `build: ./e2e`, env `BASE_URL=http://edge:8080`, `CI=1`, `HOME=/tmp`, `E2E_DEMO_FAILURE=${E2E_DEMO_FAILURE:-0}`; `user: "${HOST_UID:-1000}:${HOST_GID:-1000}"`; `ipc: host`; volumes `./e2e/test-results:/e2e/test-results` and `./e2e/playwright-report:/e2e/playwright-report` | `depends_on: edge (service_healthy)`, `profiles: ["tests"]` |

The API and the API tests share the one tmpfs Postgres but use different databases (`eos` and `eos_test`).

## web/Dockerfile: add a `test` stage
Between the `build` and `runtime` stages (so `runtime` stays the default, last stage):
```dockerfile
# test: lint, types and unit tests on the same locked dependencies (`make test` runs it).
FROM deps AS test
ENV NEXT_TELEMETRY_DISABLED=1
COPY . .
CMD ["sh", "-c", "npm run lint && npm run typecheck && npm test"]
```

## e2e/
- `package.json`: `"private": true`, `"scripts": { "test": "playwright test" }`, devDependency `"@playwright/test": "1.56.1"` (exact: it must match the Docker image `mcr.microsoft.com/playwright:v1.56.1-noble`).
- `Dockerfile`: `FROM mcr.microsoft.com/playwright:v1.56.1-noble`, `WORKDIR /e2e`, copy `package.json` + `package-lock.json`, `RUN npm ci`, copy the rest, `CMD ["npx", "playwright", "test"]`. `.dockerignore`: `node_modules`, `test-results`, `playwright-report`.
- `playwright.config.ts`: `testDir: "./tests"`, `workers: 1`, `fullyParallel: false`, `retries: 0`, `timeout: 120_000`, `expect: { timeout: 10_000 }`, `outputDir: "test-results"`, reporter `[["list"], ["html", { open: "never", outputFolder: "playwright-report" }]]`, `use: { baseURL: process.env.BASE_URL ?? "http://localhost:8080", trace: "retain-on-failure", screenshot: "only-on-failure", video: "retain-on-failure" }`, one project `chromium` (`devices["Desktop Chrome"]`, viewport 1440×900).

### e2e/tests/meeting.spec.ts: one test, two browsers
Title: `"two browsers: the facilitator advances the agenda and the second browser follows"`. Use the `page` fixture for browser A (so the configured trace/video/screenshot certainly apply) and `browser.newContext()` for browser B (close it at the end, in a `finally`). Write small helpers in the same file; comment each step in one line. Use role-based locators only (no CSS classes). Steps:
1. **Sign in through the UI** on both: `goto("/login")`, click the button whose name contains the user's name, wait for a URL matching `/teams/`. A = "Blake Brooks" (u2), B = "Casey Cho" (u3).
2. **A uses the header team menu** (this caught a real crash once): click the button named "Switch team", click `menuitemradio` "Sales", expect URL `/teams/team_sales`; open it again, click "Leadership", expect `/teams/team_lead`. B: `goto("/teams/team_lead")`.
3. Wait for the header's "Live" text on both (the SSE stream is up).
4. A clicks **"Start meeting"** → expect URL `/teams/team_lead/meetings/` + id, and the `h2` "Scorecard".
5. B: expect the status region named "Meeting in progress" (timeout 3 s), click the link **"Join meeting"**, expect `h2` "Scorecard". A: expect the list named "Attendees" to contain "Casey Cho".
6. Both show a `timer` role element.
7. A clicks **"Next: IDS"** → B must show `h2` "IDS" **within 3 s** (`{ timeout: 3_000 }`, so the assertion itself proves "follows within about a second" with slack). Same for **"Next: Conclude"** → `h2` "Conclude".
8. In Conclude: A clicks the radio **"Rate 9"**, B clicks **"Rate 8"**; both expect the text "Average 8.5" (computed by the server).
9. A clicks **"End meeting"** (the rail button), then in the `alertdialog` the button **"End meeting"** → **both** show the `h1` "Meeting summary" within 3 s, and both show "8.5".
10. **Deliberate failure for the committed artifact:** if `process.env.E2E_DEMO_FAILURE === "1"`, right after step 5 assert that B shows `h2` "IDS" with `{ timeout: 3_000 }` (it can't: the facilitator hasn't advanced). Comment it as the switch that produces `docs/artifacts/`' trace on purpose.

The test assumes a freshly seeded database (no meeting running in Leadership), which the test stack guarantees.

## scripts/test.sh
`#!/usr/bin/env bash`, `set -uo pipefail` (not `-e`: every suite runs even if an earlier one failed). From the repo root (`cd "$(dirname "$0")/.."`):
1. `export HOST_UID="$(id -u)" HOST_GID="$(id -g)"`; compose command = `docker compose -p l10-test -f compose.test.yaml`.
2. `trap` on EXIT: unless `KEEP_STACK=1`, `down -v --remove-orphans` (quietly). Before starting, also run that `down` once (a previous run may have been interrupted).
3. `rm -rf e2e/test-results e2e/playwright-report && mkdir -p` both (so the bind mounts are owned by the user, not root).
4. Build everything: `--profile tests build`. A build failure ends the script with exit 1.
5. Run, recording each exit code: `run --rm api-tests`, `run --rm web-tests`, then `up -d --wait db api web edge` (if that fails, print `logs --tail 80 api web edge` and mark E2E failed), then `run --rm e2e`.
6. Print a summary, one line per suite with PASS/FAIL, and where the Playwright report and traces are (`e2e/playwright-report/index.html`, `e2e/test-results/`). Exit 1 if any suite failed, else 0.
Keep it plain bash a reader can follow; comment each block in one line.

## Makefile
Add `test: ## Run every suite in Docker: API (pytest), web (lint, types, unit), two-browser E2E` → `./scripts/test.sh`, in the existing style (and in `.PHONY`).

## Acceptance (all must hold; paste evidence in your report)
1. `make test` from the repo root exits 0; paste the summary lines and the pytest / vitest / Playwright result lines.
2. `E2E_DEMO_FAILURE=1 make test` exits non-zero, only the E2E suite fails, and `find e2e/test-results -name trace.zip` lists at least one trace.
3. After each run, `docker ps -a --filter label=com.docker.compose.project=l10-test -q` prints nothing.
4. The containers `yet-another-eos-*` and `eos-web-dev` are still running, untouched (`docker ps --format '{{.Names}}'`).
5. `cd e2e && npx tsc --noEmit -p .` passes if you added a tsconfig (else skip).

## Final report
Files changed; how long `make test` takes end to end; the evidence above; anything you couldn't do; "Deviations / choices".
