# API

A REST API under `/api`, served by FastAPI behind the same origin as the web app (`http://localhost:8080`).

- **Interactive docs:** <http://localhost:8080/api/docs> (Swagger UI, try requests in the browser after signing in).
- **Schema:** <http://localhost:8080/api/openapi.json>, committed as [`api/openapi.json`](../api/openapi.json). The web app's TypeScript types are generated from it (`make gen-api`), so the client can't drift from the server.

## Conventions
- **Sign-in:** `POST /api/auth/login {"user_id": "u2"}` sets the httpOnly, SameSite=Lax cookie `eos_session` (signed, 7 days). Every other route reads it; there is no token header.
- **JSON** in and out, `snake_case`. Timestamps are ISO 8601 UTC with `Z`; plain dates (`due_date`, `week_start`) are `YYYY-MM-DD` in company time; weeks are named by their Monday.
- **Request bodies** reject unknown fields; strings are trimmed and length-limited; numbers are bounded and never NaN or infinite.
- **Writes** must come from the app's own pages: a `Sec-Fetch-Site` of `same-site` or `cross-site` is refused (403), and a body must be `application/json` (415).
- **Company time is computed on the server:** `GET /api/teams/{team_id}` returns `context` with `now`, `today`, `current_week`, `last_closed_week`, `current_quarter` and `timezone`.

## Errors
Every error has one shape (`details` is added when there is more to say):
```json
{"error": {"code": "forbidden", "message": "You don't have access to this team"}}
```
| Status | `code` | When |
|---|---|---|
| 401 | `unauthenticated` | No valid session cookie |
| 403 | `forbidden` | Not allowed: another team (non-admins get 403 whether or not the team exists), an Observer writing, a non-facilitator advancing, a write from another site |
| 404 | `not_found` | An id that isn't in this team |
| 409 | `conflict` | The state changed: Issue already solved, a meeting already running (`details.meeting_id` names it), a section already advanced |
| 412 | `precondition_failed` | `If-Match` is stale; `details.current` holds the current value |
| 415 | `unsupported_media_type` | A body that isn't JSON |
| 422 | `validation_error` | Bad input, or a rule (only an off-track score can become an Issue, only in Conclude can you rate…) |

## Who can do what
Roles come from the seed: **Admin** (every team in the company), **Team Member** (their teams), **Observer** (read only). The server checks every route; hiding a button is only convenience.

| Access | Routes |
|---|---|
| Public | `GET /api/health`, `GET /api/auth/users`, `POST /api/auth/login`, `POST /api/auth/logout` |
| Signed in | `GET /api/me` |
| Team reader (Admin, or member) | every `GET /api/teams/{team_id}/…`, the event stream, and `POST …/meetings/{id}/join` (Observers can attend) |
| Team writer (reader, not Observer) | every other `POST`, `PUT`, `PATCH` |
| Admin only | `GET …/audit` (the activity log) |
| Facilitator only | `POST …/meetings/{id}/advance` |
| Facilitator or Admin | `POST …/meetings/{id}/end` |
| Attendee who isn't an Observer | `PUT …/meetings/{id}/rating` (only in Conclude) |

## Endpoints
All team routes start with `/api/teams/{team_id}`.

| Method and path | What it does |
|---|---|
| `GET /api/me` | The signed-in user and the teams they can open |
| `GET /` | Team, members, eligible owners, and the company-time `context` |
| `GET /scorecard` | Every Measurable for the 13 weeks ending with the current one; each cell has `value`, `status`, `version` and `open_issue_id` |
| `PUT /measurables/{m}/scores/{week_start}` | `{"value": 8}` or `{"value": null}` to clear. Past and current weeks only. Optional `If-Match: "<version>"` |
| `POST /measurables/{m}/scores/{week_start}/issue` | Make it an Issue: **201** created, **200** it already existed (same id), 422 if the cell isn't off track |
| `POST /rocks/{rock_id}/issue` | Make it an Issue from an off-track Rock (201 / 200 / 422) |
| `POST /todos/{todo_id}/issue` | Make it an Issue from an overdue To-Do (201 / 200 / 422) |
| `GET /issues?status=open\|solved` | Open Issues in Issue order (priority 5 first down to 1, oldest first within a priority, no priority last), or solved newest first |
| `POST /issues` | `{"title", "priority"?}`; the owner is the caller |
| `PATCH /issues/{i}` | `{"priority": 1..5 \| null}`. Optional `If-Match` |
| `POST /issues/{i}/solve` | `{"resolution_note"}` (required) |
| `POST /issues/{i}/todos` | `{"title", "owner_id"}`; due in seven days, linked to the Issue |
| `GET /todos?status=open\|done\|all&created_since=` | To-Dos with `overdue` and their source Issue |
| `GET /todos/completion?week_start=` | `{due, done, rate_percent, meets_target}` for a week (default: the last closed week) |
| `PATCH /todos/{td}` | `{"done": true \| false}` |
| `GET /rocks` | Current quarter's Rocks with computed `status`, `progress_percent` and Milestones |
| `GET /meetings/active` | The running meeting's state, or `null` |
| `POST /meetings` | Start; the caller facilitates and joins. 409 with `details.meeting_id` if one is running |
| `GET /meetings/{id}` | The meeting's state (see below) |
| `POST /meetings/{id}/join` · `/advance` · `/end` | Join; move to the next section (body `{"from_section"}`, so a double click can't skip one); end and freeze the summary |
| `PUT /meetings/{id}/rating` | `{"rating": 1..10}`, changeable until the meeting ends |
| `GET /meetings/{id}/summary` | The frozen summary of an ended meeting |
| `GET /audit?limit=50&before=<id>` | Admins only: the team's audit trail, newest first, `{events, next_before}`. Each event has `actor`, `action` (`score.set`, `issue.solved`, `meeting.ended`, …), `details` (a snapshot of names and values) and a readable `summary` |
| `GET /events` | The live stream (below) |

**Meeting state** (every meeting command returns it): `status`, `section`, `section_started_at`, `section_elapsed_seconds`, `section_over_time`, `agenda` (with `planned_seconds`), `facilitator`, `attendees`, `ratings`, `average_rating`, `scorecard_week`, and `server_now`. Browsers run the timer from `server_now`, never from their own clock.

## Live updates: `GET /api/teams/{team_id}/events`
A Server-Sent Events stream (`text/event-stream`), opened with the browser's `EventSource`.

| Event | Data | What the browser does |
|---|---|---|
| `hello` | `{"server_now", "meeting": <state> \| null}`, on every (re)connect | Replaces its meeting state and refetches the team's data |
| `meeting` | `{"meeting": <state>}` after start, join, advance, rate or end | Replaces its meeting state (unless it already has a newer one, by `server_now`) |
| `invalidate` | `{"resources": ["scorecard", "issues", "todos", "rocks"]}` (some of them) | Refetches those |
| `resync` | `{}` when the server may have missed events | Refetches everything |

A comment line every 15 s keeps proxies from closing an idle stream. Events are sent only after the change commits.
