# Spec 3a: Web data layer (query hooks, live updates, formatting)

> **You are the implementation worker, not the orchestrator.** Ignore the orchestrator/delegation rules in `CLAUDE.md`: never run `glm-worker` or `glm-fleet`, implement everything yourself. Do not commit, push or switch branches. Never run `docker compose down`, `docker rm`, `docker volume rm` or anything that stops or removes containers or volumes.

You cannot ask questions. Where this spec is silent, pick the simplest conventional option and list it under "Deviations / choices" in your final report.

## Goal
Give the frontend everything the Team page (spec 3b, built next by someone else) needs, **without building any section UI**: typed TanStack Query hooks for every team endpoint, a live-update hook on the team's Server-Sent Events stream, a connection indicator in the header, and tested formatting helpers.

## Scope
Only these files (create or edit):
```
web/src/lib/queries/keys.ts            edit: add the team keys below
web/src/lib/queries/team.ts            new: useTeam, useActiveMeeting
web/src/lib/queries/scorecard.ts       new: useScorecard, usePutScore, useMakeIssue
web/src/lib/queries/issues.ts          new: useIssues, useCreateIssue, useUpdateIssuePriority, useSolveIssue, useAddIssueTodo
web/src/lib/queries/todos.ts           new: useTodos, useTodoCompletion, useSetTodoDone
web/src/lib/queries/rocks.ts           new: useRocks
web/src/lib/api/errors.ts              edit: add unwrapResponse, errorMessage, conflictCurrent (keep everything that exists)
web/src/lib/realtime/use-team-events.ts   new
web/src/lib/format.ts                  edit: add the helpers below (keep roleLabel, initials)
web/src/lib/format.test.ts             new: Vitest tests
web/vitest.config.ts                   new
web/package.json, web/package-lock.json   add devDependency `vitest` (latest 3.x or 4.x) and script "test": "vitest run"
web/src/components/shell/connection-indicator.tsx   new
web/src/components/shell/app-header.tsx             edit: render the indicator
web/src/app/teams/[teamId]/layout.tsx               edit: mount useTeamEvents
```
**Out of scope:** `web/src/app/teams/[teamId]/page.tsx` and every section component (spec 3b), the meeting page, anything under `api/`, `compose.yaml`, `Caddyfile`, `docs/`, `specs/`. No new runtime dependencies (vitest is the only new devDependency). Don't touch `web/src/lib/api/schema.d.ts` (it is generated; it is already up to date with the API).

## Read first
- `web/AGENTS.md`: this is Next.js 16; check `web/node_modules/next/dist/docs/` before using a Next API you're unsure of.
- Existing code to mirror: `web/src/lib/queries/auth.ts` (hook style), `web/src/lib/api/errors.ts` (`unwrap`, `ApiError`), `web/src/app/providers.tsx` (QueryClient defaults: retry and the 401 → /login redirect already exist globally; don't duplicate them).
- The API contract: `api/openapi.json` and the generated `web/src/lib/api/schema.d.ts`. Use `components["schemas"][...]` types; never hand-write response types.

## Setup
The worktree has no `node_modules`. Run `npm ci` in `web/` first.

## 1. Query keys (`keys.ts`)
Keep `me` and `loginUsers`. Add, all under one team prefix so one call can invalidate a whole resource:
```ts
team: (teamId: string) => ["team", teamId] as const,                        // prefix of everything below
teamDetail: (teamId: string) => ["team", teamId, "detail"] as const,
scorecard: (teamId: string) => ["team", teamId, "scorecard"] as const,
issues: (teamId: string, status: IssueStatus) => ["team", teamId, "issues", status] as const,
todos: (teamId: string) => ["team", teamId, "todos", "all"] as const,
todoCompletion: (teamId: string) => ["team", teamId, "todos", "completion"] as const,
rocks: (teamId: string) => ["team", teamId, "rocks"] as const,
activeMeeting: (teamId: string) => ["team", teamId, "meeting", "active"] as const,
/** Prefix for one live resource, as named by the SSE `invalidate` event. */
resource: (teamId: string, resource: TeamResource) => ["team", teamId, resource] as const,
```
`type IssueStatus = "open" | "solved"`, `type TeamResource = "scorecard" | "issues" | "todos" | "rocks"` (export both from `keys.ts`). Because keys are prefixes, `resource(t, "todos")` matches both the To-Do list and the completion rate, and `resource(t, "issues")` matches both Issue lists.

## 2. Errors (`errors.ts`): add, don't change what exists
```ts
/** Like unwrap, but also returns the Response (to tell 201 from 200). */
export async function unwrapResponse<T extends ApiResult>(request: Promise<T>): Promise<{ data: NonNullable<T["data"]>; response: Response }>
/** A user-facing sentence for any error (ApiError message, else "Something went wrong."). */
export function errorMessage(error: unknown): string
/** For a 412 from If-Match: the server's current version of the resource from `details.current`, else undefined. */
export function conflictCurrent<T>(error: unknown): T | undefined
```
Share the existing parsing in `unwrap` (refactor `unwrap` to call `unwrapResponse` if that's cleaner; behaviour must not change).

## 3. Query hooks
Style: one exported function per hook, a one-line JSDoc each, `queryFn: () => unwrap(client.GET(...))`, path params via `params: { path: {...} }`. All team hooks take `teamId: string` first.

**Reads**
| Hook | Endpoint | Key | Notes |
|---|---|---|---|
| `useTeam(teamId)` | `GET /api/teams/{team_id}` | `teamDetail` | `staleTime: 60_000`. Returns `TeamDetail` (members, `owner_candidates`, `viewer.can_write`, time `context`). |
| `useScorecard(teamId)` | `GET …/scorecard` | `scorecard` | |
| `useIssues(teamId, status)` | `GET …/issues?status=` | `issues(t, status)` | |
| `useTodos(teamId)` | `GET …/todos?status=all` | `todos` | the UI splits open/done itself |
| `useTodoCompletion(teamId)` | `GET …/todos/completion` | `todoCompletion` | default week (the last closed week) |
| `useRocks(teamId)` | `GET …/rocks` | `rocks` | |
| `useActiveMeeting(teamId)` | `GET …/meetings/active` | `activeMeeting` | `MeetingState \| null` (Phase 4 uses it) |

**Writes.** The API publishes a live event after every write, which also reaches the browser that made it, so mutations don't need clever cache logic. Rules:
- **No optimistic cache updates in hooks.** Components show pending values from their own mutation's `variables` while `isPending` (TanStack's "optimistic UI via variables" pattern). That keeps rollback trivial: there is nothing to roll back.
- `onSuccess`: invalidate the resources listed below (the browser that wrote shouldn't wait for its own event) and, where noted, write the server's response into the cache first.
- Don't toast inside hooks. Components decide what to show.

| Hook | Call | Variables | On success |
|---|---|---|---|
| `usePutScore(teamId)` | `PUT /api/teams/{team_id}/measurables/{measurable_id}/scores/{week_start}` body `{ value }` | `{ measurableId: string; weekStart: string; value: number \| null; ifMatch?: number }`. When `ifMatch` is a number, send header `If-Match: "<n>"` (quoted). | Replace that one cell in the cached `Scorecard` with the returned `ScoreCell` (`setQueryData`, immutable update), then invalidate `scorecard`. |
| `useMakeIssue(teamId)` | `POST …/measurables/{m}/scores/{week}/issue` | `{ measurableId; weekStart }` | Resolve to `{ issue: Issue; created: boolean }` where `created = response.status === 201` (use `unwrapResponse`). Invalidate `issues` and `scorecard`. |
| `useCreateIssue(teamId)` | `POST …/issues` body `{ title, priority }` | `{ title: string; priority: number \| null }` | Invalidate `issues`. |
| `useUpdateIssuePriority(teamId)` | `PATCH …/issues/{issue_id}` body `{ priority }` | `{ issueId: string; priority: number \| null; ifMatch?: number }` (same quoted `If-Match` rule) | Invalidate `issues`. |
| `useSolveIssue(teamId)` | `POST …/issues/{issue_id}/solve` body `{ resolution_note }` | `{ issueId: string; resolutionNote: string }` | Invalidate `issues` and `scorecard` (solving frees the scorecard cell). |
| `useAddIssueTodo(teamId)` | `POST …/issues/{issue_id}/todos` body `{ title, owner_id }` | `{ issueId: string; title: string; ownerId: string }` | Invalidate `todos` and `issues`. |
| `useSetTodoDone(teamId)` | `PATCH …/todos/{todo_id}` body `{ done }` | `{ todoId: string; done: boolean }` | Invalidate `todos` (this also refreshes the completion rate). |

Every mutation sets `mutationKey: ["team", teamId, "<operation>"]` (e.g. `["team", teamId, "putScore"]`) so a component can read pending mutations with `useMutationState` if it needs to.

**412 on scores and priority (lost-update protection).** When a write with `ifMatch` gets a 412, the hook's `onError` writes `conflictCurrent(error)` into the cache: the `ScoreCell` into its cell of the cached scorecard, or the `Issue` into the cached open list (replace by id). Then the error propagates to the component, which offers "save mine anyway" (a retry without `ifMatch`). Other errors: no cache change.

## 4. Live updates (`lib/realtime/use-team-events.ts`)
The API's stream is `GET /api/teams/{team_id}/events` (same origin; the session cookie goes with it). Messages:
| SSE event | `data` (JSON) | What to do |
|---|---|---|
| `hello` | `{ server_now: string, meeting: MeetingState \| null }` | status → `"live"`; `setQueryData(activeMeeting, meeting)`; then **invalidate every query of the team** (`queryKeys.team(teamId)`). It arrives on the first connect and on every reconnect, and invalidating on each one closes the gap between the page's first fetch and the subscription. |
| `invalidate` | `{ resources: TeamResource[] }` | `invalidateQueries({ queryKey: queryKeys.resource(teamId, r) })` for each. Ignore unknown names. |
| `meeting` | `{ meeting: MeetingState }` | `setQueryData(activeMeeting, meeting.status === "ended" ? null : meeting)` and `setQueryData(["team", teamId, "meeting", meeting.id], meeting)`. |
| `resync` | `{}` | invalidate every query of the team. |
`: ping` comments are invisible to `EventSource`; ignore them.

```ts
export type ConnectionStatus = "connecting" | "live" | "reconnecting";
export function useTeamEvents(teamId: string, options?: { enabled?: boolean }): ConnectionStatus
```
- One `EventSource` per mounted hook, created in `useEffect` keyed on `teamId` and `enabled` (default `true`). Cleanup closes it and clears any timer. When `enabled` is false, open nothing and return `"connecting"`.
- Parse each `data` with `JSON.parse` in a try/catch; on a malformed message, `console.warn` and ignore it. Validate the shape loosely with zod (already a dependency) before using it.
- `onerror`: if `readyState === EventSource.CONNECTING` the browser is retrying by itself → status `"reconnecting"`. If `readyState === EventSource.CLOSED` (the server answered with an error status, e.g. 502 while the API restarts, or 401/403) → status `"reconnecting"`, invalidate `queryKeys.me` and `queryKeys.teamDetail(teamId)` (so a lost session redirects to /login via the existing global handler, and a lost permission shows on the page), and open a new `EventSource` after a back-off of 2 s, 4 s, 8 s … capped at 30 s. Reset the back-off on the next `hello`.
- No `setState` after unmount.
- Mount it in `web/src/app/teams/[teamId]/layout.tsx`: `const team = useTeam(teamId); const connection = useTeamEvents(teamId, { enabled: team.isSuccess });` and pass `connection` to `<AppHeader teamId={teamId} connection={connection} />`. (Gating on `useTeam` means a user without access never opens a stream that would be refused.)

## 5. Connection indicator (`components/shell/connection-indicator.tsx`)
`export function ConnectionIndicator({ status }: { status: ConnectionStatus })`. A small inline element in the header, placed just left of the user menu:
- `live`: 8 px green dot (`bg-emerald-500`) + text "Live" in `text-muted-foreground text-xs`. No animation.
- `connecting`: grey dot (`bg-neutral-300`) + "Connecting…".
- `reconnecting`: amber dot (`bg-amber-500`) with `motion-safe:animate-pulse` + "Reconnecting…" in `text-amber-700`.
- `role="status"` and `aria-live="polite"` on the wrapper, so screen readers hear changes. Hide the text below `sm` (keep the dot; give the dot an `aria-hidden` and keep the text in `sr-only` there).
- `AppHeader` gets an optional `connection?: ConnectionStatus` prop; render the indicator only when it is given.

## 6. Formatting helpers (`lib/format.ts`) and tests
All times shown in the UI are **company time** (the team's `context.timezone`, `America/Chicago` in the seed). Use `Intl.DateTimeFormat("en-US", …)`. Add:
```ts
/** "2026-11-18" -> "Nov 18"; with { weekday: true } -> "Wed, Nov 18". A calendar date: never shifted by a time zone. */
export function formatPlainDate(date: string, options?: { weekday?: boolean; year?: boolean }): string
/** "2026-11-02" -> "Nov 2" (a week is named by its Monday). */
export function formatWeek(weekStart: string): string
/** "2026-11-02" -> "Nov 2–8"; "2026-10-26" -> "Oct 26 – Nov 1" (Monday to Sunday). */
export function formatWeekRange(weekStart: string): string
/** "2026-11-11" + 7 -> "2026-11-18" (calendar arithmetic, month and year roll over). */
export function addDays(date: string, days: number): string
/** An instant in company time: "2026-11-09T06:01:00Z", "America/Chicago" -> "Nov 9, 12:01 AM CST". */
export function formatDateTime(iso: string, timeZone: string): string
/** Long form for tooltips: "Mon, Nov 9, 2026, 12:01 AM CST". */
export function formatDateTimeLong(iso: string, timeZone: string): string
/** Score values: null -> "", 12 -> "12", 2.5 -> "2.5", 1234.5 -> "1,234.5", at most 4 decimals. */
export function formatScore(value: number | null): string
/** Goal text: at_least 10 -> "≥ 10", at_most 3 -> "≤ 3", between 2..4 -> "2–4", exactly 1 -> "= 1". */
export function formatGoal(goal: Goal): string
/** Parses what someone typed into a score cell. "" (after trim) -> null (clears the score). Accepts "-1.5", "1,234.5", ".5". Rejects more than 4 decimals, non-numbers, NaN/Infinity and |value| >= 1e12. */
export function parseScoreInput(text: string): { ok: true; value: number | null } | { ok: false; message: string }
/** "New deals closed · week of Nov 2" */
export function issueSourceLabel(source: IssueSource): string
```
**Trap (test it):** `new Date("2026-11-18")` is UTC midnight, which is Nov 17 in Chicago. Plain dates must be formatted with `timeZone: "UTC"` (or built by hand), never with the company zone or the browser's zone. Instants (`…Z`) are formatted with the company zone.

`parseScoreInput` error message: `"Enter a number (up to 4 decimal places)"`; for the size limit: `"That number is too large"`.

**Tests** (`web/src/lib/format.test.ts`, Vitest, `environment: "node"`, `@` alias to `src` in `vitest.config.ts`). At least:
- `formatPlainDate("2026-11-18")` is `"Nov 18"` whatever `process.env.TZ` is: set `process.env.TZ = "America/Chicago"` at the top of the test file *and* also check `"Pacific/Kiritimati"` (UTC+14) inside a test by formatting a date and comparing, or simply assert the implementation passes `timeZone: "UTC"`. Plus `{ weekday: true }` → `"Wed, Nov 18"`.
- `formatWeekRange("2026-11-02")` → `"Nov 2–8"`, `formatWeekRange("2026-10-26")` → `"Oct 26 – Nov 1"`, `formatWeekRange("2026-12-28")` → `"Dec 28 – Jan 3"`.
- `addDays("2026-11-11", 7)` → `"2026-11-18"`, `addDays("2026-12-28", 7)` → `"2027-01-04"`.
- DST: `formatDateTime("2026-11-09T05:59:00Z", "America/Chicago")` → `"Nov 8, 11:59 PM CST"`; `formatDateTime("2026-10-26T05:00:00Z", "America/Chicago")` → `"Oct 26, 12:00 AM CDT"`; `formatDateTime("2026-11-02T05:30:00Z", "America/Chicago")` → `"Nov 1, 11:30 PM CST"`.
- `formatScore`: null, 12, 2.5, 3.0 → "3", 1234.5, 0.0001.
- `formatGoal` for all four types.
- `parseScoreInput`: "", "  ", "8", "-1.5", "1,234.5", ".5", "1.23456" (error), "abc" (error), "NaN" (error), "1e3" (error: only plain decimals), "999999999999" (ok), "1000000000000" (error).
Exact `Intl` output can contain a narrow no-break space (U+202F) before AM/PM in some Node/ICU versions. Normalize it to a normal space inside the helpers so the UI and the tests are stable.

## Acceptance (run in `web/`, all must pass; paste the tail of each in your report)
```
npm ci
npm run gen:api && git diff --exit-code src/lib/api/schema.d.ts   # must be unchanged
npm run typecheck
npm run lint
npm test
npm run build
```
Also: `grep -rn "new EventSource" web/src` finds exactly one place (the hook). No `any` types (use `unknown` + narrowing). No `console.log` (a `console.warn` for malformed SSE data is fine).

## Final report
Files changed, how `useTeamEvents` handles each event and each error case, the test list, the acceptance output, and "Deviations / choices".
