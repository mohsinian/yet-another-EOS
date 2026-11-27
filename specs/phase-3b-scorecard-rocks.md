# Spec 3b: Scorecard and Rocks sections (+ a login polish fix)

> **You are the implementation worker, not the orchestrator.** Ignore the orchestrator/delegation rules in `CLAUDE.md`: never run `glm-worker` or `glm-fleet`, implement everything yourself. Do not commit, push or switch branches. Never run `docker compose down`, `docker rm`, `docker volume rm` or anything that stops or removes containers or volumes.

You cannot ask questions. Where this spec is silent, follow `specs/phase-3-ui-design.md`; where both are silent, pick the simplest conventional option and list it under "Deviations / choices" in your final report. **Don't redesign**: the design is decided.

## Goal
Build the Team page's **Scorecard** and **Rocks** sections exactly as drawn in `specs/phase-3-ui-design.md` §2, §5, §6, §7, §8, §10, and fix the `/login` badge alignment (§9). Another worker builds Issues and To-Dos at the same time in other files.

## Read first (in this order)
1. `specs/phase-3-ui-design.md`: the design. Wireframes, states, interaction rules, building blocks. It is the spec for what things look like and do.
2. `.claude/skills/emil-design-eng/SKILL.md`: interaction polish (follow it; motion stays minimal, see design §7).
3. `web/AGENTS.md`: Next.js 16; check `web/node_modules/next/dist/docs/` before using a Next API you're unsure of.
4. Existing code to use, not rewrite: `web/src/lib/queries/*.ts` (all hooks exist: `useTeam`, `useScorecard`, `usePutScore`, `useMakeIssue`, `useIssues`, `useRocks`), `web/src/lib/format.ts`, `web/src/lib/api/errors.ts` (`ApiError`, `errorMessage`, `conflictCurrent`), `web/src/lib/change-highlight.ts`, `web/src/components/team/section-card.tsx`, `web/src/components/common/*`, `web/src/components/ui/*` (shadcn on **Base UI**: compose with the `render` prop, there is no `asChild`).

## Setup
The worktree has no `node_modules`. Run `npm ci` in `web/` first.

## Scope (create or edit only these)
```
web/src/components/team/scorecard-section.tsx   replace the stub: export function ScorecardSection({ teamId }: { teamId: string })
web/src/components/team/score-cell.tsx          new: one cell (display, inline edit, issue button / marker)
web/src/components/team/rocks-section.tsx       replace the stub: export function RocksSection({ teamId }: { teamId: string })
web/src/components/team/status.tsx              new: MeasurableStatusIcon, RockStatusBadge (status visuals, icon + text)
web/src/components/auth/user-picker.tsx         the §9 login fix only
```
**Don't touch** anything else: not `page.tsx` (it already renders your two sections), not the Issues/To-Dos files (`issues-section.tsx`, `todos-section.tsx`, `issue-*.tsx`, `todo-*.tsx`, `*-dialog.tsx`, `priority-select.tsx`), not `lib/`, not `components/ui/`. No new dependencies. If you believe a shared file needs a change, don't make it: describe it in your report.

## Scorecard: implementation notes
- Data: `useScorecard(teamId)` (weeks, `current_week`, `last_closed_week`, measurables with 13 cells each), `useTeam(teamId)` (`viewer.can_write`), `useIssues(teamId, "open")` (to show the open Issue's title in the ⚑ tooltip; look it up by `open_issue_id`; fall back to "Open Issue" if not loaded).
- Markup: a real `<table>` inside a horizontally scrollable `div` (`overflow-x-auto`). `<th scope="col">` week headers, `<th scope="row">` measurable names. Column widths: name `w-56` and Goal `w-16`, both `sticky` (`left-0` and `left-56`) with `bg-card` and `z-10`, so they stay visible on horizontal scroll; week columns `min-w-[4.75rem]`. After the first successful load, scroll the container fully right once (newest weeks visible).
- Header cells: `formatWeek(week)`, a tooltip with `formatWeekRange(week)`; under the date a tiny caption "Last closed" (for `last_closed_week`, column tinted `bg-primary/5`, also on its body cells as a left/right border `border-x border-primary/20`) or "This week" (for `current_week`).
- Name cell: measurable name (`text-sm font-medium`), second line `owner.name · unit` (`text-xs text-muted-foreground`). Goal cell: `formatGoal(goal)`.
- **`ScoreCell`** props (suggested): `{ teamId, measurable, cell, canWrite, isEditing, onStartEdit, onFinishEdit(move: "next" | "none"), openIssueTitle?, isLastClosedWeek }`. The section keeps one `editing: { measurableId, weekStart } | null` state; Enter in a cell calls `onFinishEdit("next")`, which moves editing to the same week in the next measurable (or ends editing on the last row).
  - Display (writer): a `<button>` filling the cell (`h-11 w-full`, value right-aligned, status icon after the value, background tint by status). `aria-label`: `"<name>, week of <formatWeek>: <value or no score>, <status text>. Edit score"`. Observers: plain text, same look, no button.
  - Editing: an `<input inputMode="decimal">` with the same box; pre-filled with `formatScore(value)` without thousands separators (so "1234.5", not "1,234.5"), auto-focused and selected. Keys: Enter = save + `onFinishEdit("next")`; Escape = cancel + `onFinishEdit("none")` and return focus to the cell's button; blur = save if changed. Invalid text (`parseScoreInput` → `ok: false`): `aria-invalid`, red ring, the message in a small absolutely-positioned bubble under the input (`role="alert"`); Enter does nothing; blur with invalid text discards the edit and toasts `toast.error("Score not saved", { description: message })`.
  - Save: only if the parsed value differs from the cell's value. `usePutScore(teamId).mutate({ measurableId, weekStart, value, ifMatch: <cell.version when editing started> })`. While pending show `formatScore(variables.value)` in `text-muted-foreground` with a 12 px `LoaderCircleIcon animate-spin` in place of the status icon; keep the cell's size fixed (no layout shift).
  - Errors: 412 → the hook already put the server's cell in the cache; `toast.warning("Someone else changed this score to <formatScore(current.value) or 'empty'>.", { action: { label: "Use my <value or 'empty'>", onClick: () => mutate({ …same, ifMatch: undefined }) } })`. Anything else → `toast.error("Couldn't save the score", { description: errorMessage(error) })`.
  - Issue controls, absolutely positioned at the cell's top-right corner (`size-5` buttons, `[&_svg]:size-3`), never overlapping the value (leave right padding in cells):
    - `open_issue_id` set (everyone): a filled flag (`FlagIcon` with `fill-current text-primary`) button; tooltip "Open Issue: <title>"; click → `revealElement("issue-" + id, "issues")`.
    - else, writer and `status === "off_track"`: a `FlagIcon`-plus button (`MessageSquarePlusIcon` or `FlagIcon` with a small `+`; pick one, list it) with `aria-label="Make it an Issue"` and the same tooltip text; visible with `opacity-0 group-hover/row:opacity-100 focus-visible:opacity-100` (the `<tr>` gets `group/row`), **always visible when `isLastClosedWeek`**. Click → `useMakeIssue(teamId).mutate({ measurableId, weekStart })`; disable while pending. Success: `toast.success(result.created ? "Issue created" : "Already an Issue", { description: result.issue.title, action: { label: "View", onClick: () => revealElement("issue-" + result.issue.id, "issues") } })`. Error: `toast.error("Couldn't make it an Issue", { description: errorMessage(error) })`.
  - Empty cells: "–". Tooltips per design §2 for an empty closed week and the pending current week.
- Live highlight: `useChangeHighlight(tableContainerRef, map)` where `map` has key `"<measurableId>:<weekStart>"` → `` `${value}|${status}|${open_issue_id}` `` (memoize with `useMemo` on the query data); each `<td>` gets `data-change-key`.
- States: loading = skeleton grid (6 rows × 8 columns of `Skeleton h-11`), error = `ErrorState` "Couldn't load the Scorecard" with retry, empty = `EmptyState` "No Measurables yet".
- Header: title "Scorecard", meta "Last 13 weeks", icon `GaugeIcon`. Below the table, a one-line legend: ✓ on track · ✗ off track · ◷ pending · ⚑ open Issue (`text-xs text-muted-foreground`, `px-4 py-2`).

## Rocks: implementation notes
- Data: `useRocks(teamId)`, `useTeam(teamId)` for `context.current_quarter` ("2026-Q4" → show "Q4 2026").
- shadcn `Accordion` with `multiple` (Base UI prop), nothing open by default. One `AccordionItem` per Rock. Trigger row: title (`font-medium`, wraps), owner (`text-muted-foreground`), `RockStatusBadge`, a progress bar (shadcn `Progress` with `value={progress_percent}`, width `w-28`, its indicator with `transition-[width] duration-300 ease-out`) and the percent as text (`tabular-nums w-10 text-right`). On narrow screens the owner/status/progress wrap under the title.
- When `status !== set_status`: muted line under the title, e.g. "Set as on track · off track because a milestone is past due" (status texts: on_track "on track", off_track "off track", complete "complete").
- Panel: milestones list; each: `CircleCheckIcon` (done, green) or `CircleIcon` (not done, muted), title, "Past due" `Badge variant="destructive"` when `past_due`, due date `formatPlainDate(due_date, { weekday: true })` right-aligned. No milestones: "No milestones." in muted text.
- `RockStatusBadge` (in `status.tsx`): on_track → `CircleCheckIcon` + "On track" (green text on `bg-status-on-track`); off_track → `CircleXIcon` + "Off track" (red on `bg-status-off-track`); complete → `CheckCheckIcon` + "Complete" (`bg-primary/10 text-primary`). `MeasurableStatusIcon` (in `status.tsx`): on_track `CheckIcon` green, off_track `XIcon` red, pending `ClockIcon` grey, each with an `sr-only` text ("on track", …) unless the caller passes `decorative`.
- States: loading skeleton (4 rows), error with retry, empty "No Rocks this quarter."
- Header: title "Rocks", icon `TargetIcon`, meta "Q4 2026".

## Login fix (§9)
In `user-picker.tsx`, the role badges must line up in one column: put the user's team names on a second line under their name (`text-xs text-muted-foreground`), and keep the badge in a fixed right-hand column. Change nothing else about the login flow.

## Acceptance (run in `web/`, all must pass; paste the tail of each in your report)
```
npm ci
npm run typecheck
npm run lint
npm test
npm run build
```
Also: no `any`, no `console.log`, no hard-coded team/user ids or dates (everything comes from the API), no colour-only status (every status has an icon and text or sr-only text).

## Final report
Files changed; how keyboard editing works (Enter/Esc/blur/focus return); how 412 is handled; anything you couldn't do; "Deviations / choices".
