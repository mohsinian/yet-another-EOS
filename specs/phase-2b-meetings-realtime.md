# Spec 2b: Meetings API and real-time events (SSE + Postgres LISTEN/NOTIFY)

> **You are the implementation worker, not the orchestrator.** Ignore the orchestrator/delegation rules in `CLAUDE.md`: never run `glm-worker` or `glm-fleet`, implement everything yourself. Do not commit, push or switch branches. Never run `docker compose down`, `docker rm`, `docker volume rm` or anything that stops or removes containers or volumes.

You are adding the Level 10 Meeting endpoints and the live-update stream to an existing FastAPI backend (EOS-style app). Another worker is building the Scorecard/Issues/To-Dos/Rocks endpoints **in parallel** in other files; they are **not** available to you, so your tests change data with SQL where needed. You cannot ask questions: where this spec is silent, choose the simplest conventional option and list it under "Deviations / choices" in your final report.

## Goal
A team can run one Level 10 Meeting at a time: an Admin or Team Member starts it and becomes the facilitator, anyone who can read the team joins, only the facilitator advances or ends it, attending non-observers rate it in Conclude, and the summary is frozen at the end. Every browser on the team gets changes within about a second over Server-Sent Events. The server owns the meeting state and timer, so reconnects and late joins simply re-read it.

## Scope
Create or replace only these files (all under `api/`):
- `app/api/routes/meetings.py`, `app/api/routes/events.py`: these exist as stubs with `router = APIRouter(tags=[...])`. Keep the names, the `router` variable and the tags; they are already included in `app/api/router.py`.
- `app/schemas/meetings.py`, `app/services/meetings.py`
- `app/realtime/__init__.py` (empty), `app/realtime/broker.py`
- `app/main.py`: **only** to start/stop the broker in the existing lifespan (see "Broker").
- `pyproject.toml` + `uv.lock`: **only** `uv remove sse-starlette` (we use Starlette's own `StreamingResponse`). Add nothing.
- `tests/api/test_meetings.py`, `tests/api/test_meeting_authz.py`, `tests/realtime/test_broker.py`, `tests/realtime/test_sse_stream.py`

**Do not create or modify anything else.** In particular not: `app/api/router.py`, `app/deps.py`, `app/errors.py`, `app/auth.py`, `app/models.py`, `app/db.py`, `app/clock.py`, `app/config.py`, `app/seed.py`, `app/cli.py`, `app/domain/*`, `app/services/events.py`, `app/services/meeting_summary.py`, `app/services/teams.py`, `app/services/report_data.py`, `app/schemas/common.py` and the other existing schemas, `alembic/*`, `api/openapi.json`, any `conftest.py`, existing tests, the other worker's files (`routes/scorecard.py`, `routes/issues.py`, `routes/todos.py`, `routes/rocks.py` and their schemas/services), and anything outside `api/`. If you believe a forbidden file needs a change, don't make it: describe it in your report.

## Read first
- `docs/PLAN.md` §2.3 (clock), §2.4 (authz), §2.7 (meetings, real time, recovery), §2.8–§2.9 (API conventions, endpoint table).
- `api/app/deps.py` (`TeamRead`, `TeamWrite`, `SessionDep`, `ClockDep`, `TeamAccess`), `api/app/errors.py` (`NotFound`, `Forbidden`, `Conflict`, `ValidationFailed`).
- `api/app/api/routes/teams.py` + `api/app/services/teams.py`: **mirror this style** (thin route, service functions, Pydantic models, `operation_id`, `summary`, `responses=` with `ErrorResponse` from `app.schemas.meta`). `team_time_context()` gives company-time facts.
- `api/app/services/events.py`: `TeamEvent`, `CHANNEL`, `publish_meeting(session, team_id, meeting_id)`. Events are sent by Postgres **on commit**.
- `api/app/services/meeting_summary.py`: `compute_summary(session, meeting)` builds the frozen summary dict. Use it as is.
- `api/app/domain/rules.py`: `meeting_rating(ratings)`, `meeting_scorecard_week(started_at, tz)`.
- `api/app/models.py` (`Meeting`, `MeetingAttendee`, `MeetingRating`, `User`) and `api/alembic/versions/0001_initial.py`: the unique index `uq_meetings_one_active_per_team` (one meeting with `ended_at IS NULL` per team), the rating CHECK 1–10, and the triggers that reject observers as facilitators/raters and non-members (admins are allowed everywhere).
- `api/tests/api/conftest.py` (`client_as`, `assert_error`), `api/tests/conftest.py` (`app`, `session`, `clock`, `migrated_database`; the clock is a `FixedClock` at `2026-11-11T15:00:00Z`), and `api/tests/api/test_auth.py` for test style.

## Conventions
1. Thin routes (`TeamRead` or `TeamWrite`, `SessionDep`, `ClockDep`), logic in `app/services/meetings.py`. **Services never commit**: they flush and call `publish_meeting(...)`; the route commits once at the end.
2. Every timestamp is `clock.now()`. Never `datetime.now()`, `time.time()` for business time, or SQL `now()`.
3. Every lookup is team-scoped: a meeting id that isn't in this team → 404 "Meeting not found".
4. Input models: `model_config = ConfigDict(extra="forbid")`. Outputs: aware UTC datetimes, `date`s, numbers as JSON numbers (`float` for the average rating).
5. Plain, readable code with a module docstring in each file and short "why" docstrings. The reader is learning FastAPI; explain the SSE and broker flow in their module docstrings in a few sentences.

## Meeting state (`app/schemas/meetings.py`)
```text
Section          = "scorecard" | "ids" | "conclude"
AgendaItem       { key: Section, title: str, planned_seconds: int }
Attendee         { id, name, role: "admin"|"team_member"|"observer", joined_at }
Rating           { user: UserRef, rating: int }
MeetingState {
  id, team_id,
  status: "active" | "ended",
  facilitator: UserRef,
  started_at, ended_at: datetime|null,
  section: Section, section_started_at,
  agenda: AgendaItem[3],          # always [scorecard "Scorecard" 300, ids "IDS" 3600, conclude "Conclude" 600]
  section_elapsed_seconds: int,   # whole seconds from section_started_at to now (to ended_at once ended); never negative
  section_over_time: bool,        # section_elapsed_seconds > planned_seconds of the current section
  scorecard_week: date,           # meeting_scorecard_week(started_at, company tz): the last closed week at the start
  attendees: Attendee[],          # ordered by joined_at, id
  ratings: Rating[],              # ordered by user id
  average_rating: float|null,     # meeting_rating(...) as float, e.g. 8.3
  server_now: datetime,           # clock.now() when the state was built; clients use it to sync their timer
}
```
`AGENDA` is a module constant in `app/services/meetings.py`. Build the state in **one** service function, `async def meeting_state(session, meeting: Meeting, now: datetime) -> MeetingState`. The routes and the broker both use it.

`MeetingSummary` is a Pydantic model that mirrors exactly the dict `compute_summary()` returns: `meeting_id, team_id, started_at, ended_at, facilitator {id, name}, scorecard_week, measurables [{id, name, unit, owner {id, name}, value: float|null, status}], issues_solved [{id, title, resolution_note, solved_at}], todos_created [{id, title, owner {id, name}, due_date}], attendees [{id, name, role}], ratings [{user_id, name, rating}], rating: float|null`.

## Endpoints
All under `/api/teams/{team_id}`. Order of checks inside each: 404 (meeting not in team) → 403 (role / facilitator / attendee) → 409 (wrong state) → 422.

| # | Method, path | Auth | operation_id | Body | Success |
|---|---|---|---|---|---|
| 1 | `GET /meetings/active` | R | `getActiveMeeting` | — | 200 `MeetingState` or `null` |
| 2 | `POST /meetings` | W | `startMeeting` | — | 201 `MeetingState` |
| 3 | `GET /meetings/{meeting_id}` | R | `getMeeting` | — | 200 `MeetingState` |
| 4 | `POST /meetings/{meeting_id}/join` | R | `joinMeeting` | — | 200 `MeetingState` |
| 5 | `POST /meetings/{meeting_id}/advance` | W + facilitator | `advanceMeeting` | optional `{from_section: Section}` | 200 `MeetingState` |
| 6 | `PUT /meetings/{meeting_id}/rating` | W + attendee | `rateMeeting` | `{rating: int 1–10}` | 200 `MeetingState` |
| 7 | `POST /meetings/{meeting_id}/end` | W + facilitator | `endMeeting` | — | 200 `MeetingState` (status `ended`) |
| 8 | `GET /meetings/{meeting_id}/summary` | R | `getMeetingSummary` | — | 200 `MeetingSummary` |
| 9 | `GET /events` | R | `streamTeamEvents` | — | 200 `text/event-stream` |

1. **Active meeting**: the team's meeting with `ended_at IS NULL`, or `null`.
2. **Start**: if an active meeting exists → `Conflict("A meeting is already running for this team", details={"meeting_id": ...})`. Otherwise insert the meeting (`facilitator_id` = caller, `started_at = section_started_at = now`, `current_section = "scorecard"`) and the caller's attendee row (`joined_at = now`), then flush. **Two people can click Start at the same moment**: if the flush raises `IntegrityError` (the unique index `uq_meetings_one_active_per_team`), `await session.rollback()`, load the active meeting and raise the same 409. Explain in a docstring that the database index, not the pre-check, is what guarantees one meeting. Publish, commit, 201.
3. **Get**: active or ended.
4. **Join**: ended → 409 "The meeting has ended". Insert the attendee with `ON CONFLICT DO NOTHING` (joining twice is fine and keeps the first `joined_at`). Observers may join (`TeamRead`). Publish only if a row was inserted.
5. **Advance**: caller isn't the facilitator → 403 "Only the facilitator can move the meeting on". Lock the row (`SELECT … FOR UPDATE`). Ended → 409. If `from_section` is given and differs from the current section → 409 "The meeting has already moved on" (protects against double clicks). Section is `conclude` → 409 "Conclude is the last section; end the meeting instead". Else move to the next section with `section_started_at = now`. The body is optional: `body: AdvanceRequest | None = None`. Publish.
6. **Rate**: `RatingRequest {rating: int}` with `Field(ge=1, le=10)` and `strict=True` (so `"8"` is rejected). Ended → 409 "The meeting has ended". Caller isn't an attendee → 403 "Join the meeting to rate it". Section isn't `conclude` → 409 "Ratings open in Conclude". Upsert (`ON CONFLICT (meeting_id, user_id) DO UPDATE SET rating, rated_at`). Observers get 403 from `TeamWrite`. Publish.
7. **End**: not the facilitator → 403. Lock the row. Already ended → 409. Set `ended_at = now`, flush, then `meeting.summary = await compute_summary(session, meeting)` (this freezes it). Publish. Return the state.
8. **Summary**: not ended → 409 "The meeting hasn't ended yet". Return `MeetingSummary.model_validate(meeting.summary)`, the **stored** copy, never recomputed. This is what keeps past summaries unchanged after later edits. Works for the seeded `mt1` and `mt2`.
9. **Events (SSE)**: see below.

## Real time

### Message format (what the browser receives)
Each message is `event: <name>\ndata: <one-line JSON>\n\n`, built by one helper `format_sse(name: str, data: dict) -> str` in `app/realtime/broker.py`.
- `retry: 2000\n\n`: sent first; it tells EventSource to reconnect after 2 s.
- `hello` `{"server_now": "...Z", "meeting": MeetingState | null}`: sent on every (re)connect with the team's active meeting.
- `meeting` `{"meeting": MeetingState}`: after any change to a meeting of the team (including the end, where `status` is `ended`).
- `invalidate` `{"resources": ["issues", ...]}`: team data changed; the browser refetches those lists.
- `resync` `{}`: the server may have missed events (LISTEN reconnected, or this subscriber fell behind); the browser refetches everything.
- `: ping\n\n`: a heartbeat comment every `HEARTBEAT_SECONDS = 15` (module constant, tests monkeypatch it) when nothing else was sent.
JSON comes from `model_dump(mode="json")` and `json.dumps(..., separators=(",", ":"))`.

### Broker (`app/realtime/broker.py`)
One per API process. It owns a dedicated **asyncpg** connection that LISTENs on `app.services.events.CHANNEL` and fans events out to in-memory subscriber queues.
```python
class Subscription:            # one per open SSE stream
    team_id: str
    queue: asyncio.Queue[str]  # formatted SSE messages, maxsize=100

class Broker:
    def __init__(self, database_url: str, sessionmaker, clock, *, queue_size: int = 100) -> None
    async def start(self) -> None     # start the connection loop and wait up to 5 s for LISTEN to be up (log a warning and continue if not)
    async def stop(self) -> None      # cancel tasks, close the connection, idempotent
    def subscribe(self, team_id: str) -> Subscription
    def unsubscribe(self, subscription: Subscription) -> None
    @property
    def listening(self) -> bool       # True while the LISTEN connection is up
```
- DSN for asyncpg: `make_url(database_url).set(drivername="postgresql").render_as_string(hide_password=False)`.
- **Connection loop task**: connect, `add_listener(CHANNEL, callback)`, register `add_termination_listener` to notice a dropped connection, wait until it drops (or `stop()`), then reconnect with backoff (0.5 s doubling to 5 s). After every **re**connect (not the first connect), put `resync` into every subscriber's queue, because events may have been lost while disconnected.
- **Callback** (sync, from asyncpg): `TeamEvent.from_json(payload)`; ignore `None`; otherwise put the event on an internal `asyncio.Queue`.
- **Dispatch loop task**: a *single* task that takes events off the internal queue **in order** and handles them one at a time, so a browser never receives an older meeting state after a newer one:
  - `invalidate` → `format_sse("invalidate", {"resources": [...]})` to that team's subscribers;
  - `meeting` → open a short session from `sessionmaker`, load the meeting, build `meeting_state(session, meeting, clock.now())` **once**, and send `format_sse("meeting", {"meeting": ...})` to that team's subscribers. A missing meeting is ignored. An exception is logged and the loop keeps running.
- **Fan-out**: `put_nowait` into each subscriber of `event.team_id` only. On `asyncio.QueueFull`, empty that queue and put a single `resync` (the client refetches instead of the server buffering forever).
- **Wiring in `app/main.py`**: in the lifespan, after the clock is created: `app.state.broker = Broker(settings.database_url, app.state.sessionmaker, app.state.clock)` and `await app.state.broker.start()`; on shutdown `await app.state.broker.stop()` **before** `engine.dispose()`. Add a `get_broker(request)` dependency in `app/realtime/broker.py`.

### SSE route (`app/api/routes/events.py`)
`GET /api/teams/{team_id}/events`, `TeamRead`, `operation_id="streamTeamEvents"`, `response_class=StreamingResponse`, OpenAPI `responses={200: {"content": {"text/event-stream": {}}, "description": ...}, 401/403/404: ErrorResponse}`.
1. Authorization comes from `TeamRead` (401/403 are normal JSON errors before any streaming).
2. **Release the request's DB session before streaming**: `await session.close()`. Otherwise every open stream would hold a pooled connection for hours and a few tabs would exhaust the pool.
3. Subscribe **first**, then build `hello` from a fresh short-lived session (`request.app.state.sessionmaker`), so no event can slip in between.
4. Generator: yield `retry`, then `hello`, then loop on `asyncio.wait_for(subscription.queue.get(), HEARTBEAT_SECONDS)`, yielding each message, or `: ping` on timeout. In `finally:` unsubscribe. Starlette cancels the generator when the client disconnects.
5. Headers: `Cache-Control: no-cache`, `X-Accel-Buffering: no`.

## Tests (all required)
Seed users: u1 admin (seeded only in team_lead), u2 team_member (team_lead + team_sales), u3/u4 team_member (team_lead), u5 observer (team_lead), u6 team_member (team_sales only). Use `client_as(...)`, `assert_error(...)`, the `clock` fixture (`clock.advance(minutes=...)`, `clock.set(...)`) and the `session` fixture for SQL.

**`tests/api/test_meetings.py`**
- u2 starts in team_lead → 201: status active, facilitator u2, section `scorecard`, attendees `[u2]`, `scorecard_week` `2026-11-02`, agenda planned seconds `[300, 3600, 600]`, `started_at` = `server_now` = `2026-11-11T15:00:00Z`, elapsed 0, not over time. `GET /meetings/active` returns it; `GET /teams/team_sales/meetings/active` returns `null`.
- Second start by u3 → 409 with `details.meeting_id`; observer u5 → 403; u6 → 403.
- **Concurrent start**: u1, u2, u3, u4 call start together (`asyncio.gather`) → exactly one 201, three 409; one active meeting in the DB.
- Join: u3 → attendees `[u2, u3]`; again → still two (first `joined_at` kept); observer u5 → 200 and listed; u6 → 403.
- Timer: `clock.advance(minutes=6)` → `section_elapsed_seconds` 360, `section_over_time` true, section still `scorecard` (never auto-advances).
- Advance: u3 → 403; u2 → `ids` with `section_started_at` = now; u2 with `{"from_section": "scorecard"}` → 409; u2 → `conclude`; u2 again → 409.
- Rating: before Conclude → 409; in Conclude u2 rates 8 → average 8.0; u3 rates 9 → 8.5; u3 changes to 7 → 7.5 (ratings listed by user id); observer u5 (an attendee) → 403; u4 (not an attendee) → 403; `0`, `11`, `"8"`, `8.5` → 422.
- End: u3 → 403; u2 → 200 status `ended`; then advance / rate / join / end → 409; `GET /meetings/active` → `null`; a new meeting can be started.
- **Summary**: start at 15:00 (u2), u3 joins. Using SQL through `session` (commit each change) with timestamps inside the meeting: solve `i3` (`solved_at` 15:20, `resolution_note` "Rota agreed") and insert a To-Do for team_lead owned by u4 created at 15:25 (let the id default, `due_date` 2026-11-18). Advance the clock to 16:00, advance to Conclude, u2 rates 8, u3 rates 9, end at 16:10. Summary: `scorecard_week` `2026-11-02`; statuses `m1 off_track, m2 on_track, m3 off_track, m4 on_track, m5 off_track`; `issues_solved` = `[i3]`; `todos_created` = the new To-Do; attendees `[u2, u3]`; rating 8.5. Then change the m1 2026-11-02 score to 20 via SQL: the summary still says m1 `off_track` (frozen).
- Seeded summaries: `mt1` → `scorecard_week` `2026-10-19`, `issues_solved` `[i7]`, `todos_created` `[t20]`, attendees u1–u5, rating 8.0. `mt2` → `2026-10-26`, `[i6]`, `[t30]`, rating 8.3. Summary of an active meeting → 409.
- A team_sales meeting id requested under `/teams/team_lead/...` → 404.

**`tests/api/test_meeting_authz.py`**: parametrized over endpoints 1–8 for team_lead: no session → 401 everywhere; u6 → 403 everywhere (reads included); observer u5 → GETs and join 200, start/advance/rate/end 403.

**`tests/realtime/test_broker.py`** (real Postgres; build a `Broker` on `migrated_database` with the test `engine`'s sessionmaker and a `FixedClock`; `await broker.start()` / `stop()`):
- A subscriber on team_lead receives `event: invalidate` with `["issues"]` within 2 s after `publish_invalidate` + commit; a team_sales subscriber receives nothing.
- After starting a meeting through SQL and `publish_meeting` + commit, the team_lead subscriber receives `event: meeting` whose JSON has that meeting id and section `scorecard`.
- Order: three meeting events published in one transaction for the same meeting arrive in order (all parse).
- Overflow: a subscriber with `queue_size=2` that never reads ends up with exactly one `resync` message after 5 events.
- Reconnect: terminate the broker's backend with `SELECT pg_terminate_backend(pid)` from another connection (find the pid via `pg_stat_activity` where `query LIKE 'LISTEN%'` or the asyncpg connection's `get_server_pid()`), then within 10 s the subscriber receives `event: resync`, `broker.listening` is true again, and a new `publish_invalidate` is delivered.
- `unsubscribe` stops delivery.

**`tests/realtime/test_sse_stream.py`** (real HTTP, because `httpx.ASGITransport` can't stream an endless response): serve the `app` fixture (its lifespan is already running) with `uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, lifespan="off", log_level="warning"))` started as an `asyncio` task; wait for `server.started`; read the port from `server.servers[0].sockets[0].getsockname()[1]`; set `server.should_exit = True` and await the task in teardown. Use `httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}")` clients signed in via `POST /api/auth/login`.
- u3 opens the stream: the first messages are `retry` and `hello` with `meeting: null`. u2 starts a meeting → u3 receives `event: meeting` (section `scorecard`) within 2 s; u2 advances → `meeting` with section `ids` within 2 s.
- Late joiner: a new stream opened after the start gets `hello` with the active meeting (section `ids`).
- Heartbeat: with `HEARTBEAT_SECONDS` monkeypatched to 0.2, an idle stream yields a `: ping` line.
- Streams don't hold DB connections: open 20 streams at once (more than the pool's 15), then `GET /api/teams/team_lead/meetings/active` still answers within 2 s.
- u6 → 403 JSON (no stream); no session → 401.

## Acceptance (run from `api/`; every command must succeed)
```sh
uv remove sse-starlette && uv sync
uv run ruff check . && uv run ruff format --check .
uv run pytest                     # everything green: the existing tests plus yours
uv run python -m app.cli export-openapi --out /tmp/openapi-2b.json   # schema builds; do NOT overwrite api/openapi.json
docker build --target test -t yae-api-test:2b .                      # the image still builds without sse-starlette
```
The dev Postgres runs in Docker at `127.0.0.1:55432` (user/password `eos`); the test fixtures create their own database there. Don't start long-running servers outside the tests.

## Final report (print at the end)
Files created or changed; the exact acceptance results (pytest summary line); every deviation or choice you made and why; anything unfinished.
