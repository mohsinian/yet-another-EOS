# Spec 3c: Issues and To-Dos sections

> **You are the implementation worker, not the orchestrator.** Ignore the orchestrator/delegation rules in `CLAUDE.md`: never run `glm-worker` or `glm-fleet`, implement everything yourself. Do not commit, push or switch branches. Never run `docker compose down`, `docker rm`, `docker volume rm` or anything that stops or removes containers or volumes.

You cannot ask questions. Where this spec is silent, follow `specs/phase-3-ui-design.md`; where both are silent, pick the simplest conventional option and list it under "Deviations / choices" in your final report. **Don't redesign**: the design is decided.

## Goal
Build the Team page's **Issues** and **To-Dos** sections exactly as drawn in `specs/phase-3-ui-design.md` §3, §4, §6, §7, §8, §10: lists, tabs, priority, the three dialogs (New Issue, Solve, Add To-Do), marking To-Dos done/undone. Another worker builds Scorecard and Rocks at the same time in other files.

## Read first (in this order)
1. `specs/phase-3-ui-design.md`: the design. Wireframes, states, interaction rules, building blocks.
2. `.claude/skills/emil-design-eng/SKILL.md` (interaction polish) and `.claude/skills/ask-sonner/SKILL.md` (toasts).
3. `web/AGENTS.md`: Next.js 16; check `web/node_modules/next/dist/docs/` before using a Next API you're unsure of.
4. Existing code to use, not rewrite: `web/src/lib/queries/*.ts` (all hooks exist: `useTeam`, `useIssues`, `useCreateIssue`, `useUpdateIssuePriority`, `useSolveIssue`, `useAddIssueTodo`, `useTodos`, `useTodoCompletion`, `useSetTodoDone`), `web/src/lib/format.ts`, `web/src/lib/api/errors.ts` (`ApiError`, `errorMessage`, `conflictCurrent`), `web/src/lib/change-highlight.ts`, `web/src/components/team/section-card.tsx`, `web/src/components/common/*`, `web/src/components/ui/*` (shadcn on **Base UI**: compose with the `render` prop, there is no `asChild`; check the component files for the exact props, e.g. `Select`'s `onValueChange`, `Checkbox`'s `onCheckedChange`, `Dialog`'s `open`/`onOpenChange`).

## Setup
The worktree has no `node_modules`. Run `npm ci` in `web/` first.

## Scope (create or edit only these)
```
web/src/components/team/issues-section.tsx     replace the stub: export function IssuesSection({ teamId }: { teamId: string })
web/src/components/team/issue-row.tsx          new: one open or solved Issue row
web/src/components/team/priority-select.tsx    new
web/src/components/team/new-issue-dialog.tsx   new
web/src/components/team/solve-issue-dialog.tsx new
web/src/components/team/add-todo-dialog.tsx    new
web/src/components/team/todos-section.tsx      replace the stub: export function TodosSection({ teamId }: { teamId: string })
web/src/components/team/todo-row.tsx           new
```
**Don't touch** anything else: not `page.tsx` (it already renders your two sections), not the Scorecard/Rocks files (`scorecard-section.tsx`, `score-cell.tsx`, `rocks-section.tsx`, `status.tsx`), not `lib/`, not `components/ui/`, not `user-picker.tsx`. No new dependencies. If you believe a shared file needs a change, don't make it: describe it in your report.

## Issues: implementation notes
- Data: `useIssues(teamId, "open")` and `useIssues(teamId, "solved")` (both fetched up front so both tab counts show), `useTeam(teamId)` (`viewer.can_write`, `owner_candidates`, `context.today`, `context.timezone`, signed-in user = `viewer.id`).
- Header (`SectionCard`): title "Issues", icon `MessageSquareWarningIcon`; `actions` = Tabs (`Open · n`, `Solved · n`) and, for writers, `<Button size="sm"><PlusIcon/> New Issue</Button>`. Tabs state lives in the section (default "open").
- Open list: render the API order as is (never sort on the client). Each `IssueRow` (`<li id={"issue-" + id} data-change-key={id}>`):
  - line 1: position number (`w-5 text-muted-foreground tabular-nums`), title (wraps, `break-words`), and on the right the `PrioritySelect` (writers) or a read-only priority pill (observers: the number or "–", with `aria-label="Priority <n>"` / "No priority").
  - line 2: `owner.name · <created>` where created = `formatPlainDate` of the company-time date of `created_at`. Use `formatDateTime(created_at, tz)` in a tooltip for the full time. Then the source chip if `source` (outline `Badge` with `FlagIcon`, text `issueSourceLabel(source)`, rendered as a button → `revealElement("scorecard")`). Right side: row actions for writers: `Add To-Do` and `Solve` (`variant="outline" size="sm"`).
  - Company-time date of an instant: don't slice the ISO string (UTC date can differ). Use `Intl.DateTimeFormat("en-US", { timeZone: tz, month: "short", day: "numeric" })`, or add a small local helper in your file. Don't edit `lib/format.ts`.
- Solved list (`status=solved`, API order = newest first): title, `Solved <formatDateTime(solved_at, tz)>` on the right of line 1; line 2 owner · source chip; line 3 the resolution note in quotes (`text-sm`, wraps, `whitespace-pre-wrap`). Writers get `Add To-Do` on solved rows too.
- `PrioritySelect` props `{ teamId, issue }`: shadcn `Select` with items `5 · highest`, `4`, `3`, `2`, `1 · lowest`, `No priority` (values "5".."1", "none"). Trigger is compact (`w-16`), shows the number or "–", `aria-label="Priority"`, tooltip "Priority: 5 is highest". On change: `useUpdateIssuePriority(teamId).mutate({ issueId, priority, ifMatch: issue.version })`; while pending the trigger shows the new value (from `variables`). 412 → `toast.warning("Someone else changed the priority to <current.priority ?? 'none'>.", { action: { label: "Use mine (<mine ?? 'none'>)", onClick: retry without ifMatch } })`. 409 → `toast.error(errorMessage(error))`. Other errors → `toast.error("Couldn't change the priority", { description: errorMessage(error) })`.
- Dialogs are controlled by the section: `const [dialog, setDialog] = useState<{ kind: "new" } | { kind: "solve"; issue: Issue } | { kind: "todo"; issue: Issue } | null>(null)`; render one of each dialog component with `open` derived from it.
- Live highlight: `useChangeHighlight(listRef, map)` with id → `` `${priority}|${title}` `` for the visible tab's list (memoized).
- States: loading skeleton (5 two-line rows), error "Couldn't load Issues" + retry, empty per design §6 (open and solved differ).

## Dialogs (react-hook-form + zod via `@hookform/resolvers/zod`)
Common: shadcn `Dialog` (`open`, `onOpenChange`), `DialogHeader`/`DialogTitle`/`DialogDescription`, fields with `Label` + `Input`/`Textarea`/`Select`, `DialogFooter` with `Cancel` (outline) and the submit button. Focus starts in the first field. Submit shows `LoaderCircleIcon animate-spin` and is disabled while pending; the dialog stays open while pending. On success: `reset()`, close, `toast.success(...)`. On a server error: a form-level message inside the dialog (`<p role="alert" className="text-sm text-destructive">`), no toast. Validation messages under the field (`aria-invalid`, `aria-describedby`). Character counter (`text-xs text-muted-foreground`, e.g. "183/200") shown once the length passes 90% of the limit. Closing resets the form.
- **New Issue** (`NewIssueDialog { teamId, open, onOpenChange }`): Title (`z.string().trim().min(1, "Enter a title").max(200, "Keep it under 200 characters")`), Priority select (same options as `PrioritySelect`, default "No priority"), static text "Owner: you (<your name>)" (your name from `team.members` by `viewer.id`). Enter in the title submits. → `useCreateIssue`. Toast "Issue created".
- **Solve** (`SolveIssueDialog { teamId, issue, open, onOpenChange }`): shows the Issue title as the description; Resolution note `Textarea` (`trim().min(1, "Write what the team decided").max(2000)`); hint "Solved Issues can't be reopened." Ctrl/Cmd+Enter submits. → `useSolveIssue`. Toast "Issue solved". A 409 (already solved by someone else) shows the server message in the form-level error.
- **Add To-Do** (`AddTodoDialog { teamId, issue, open, onOpenChange }`): "From Issue: <title>" as the description; Title (`trim().min(1, "Enter a title").max(200)`); Owner select from `team.owner_candidates` (default = `viewer.id` if it is a candidate, else empty and required: "Choose an owner"); read-only line "Due <formatPlainDate(addDays(team.context.today, 7), { weekday: true })> (in 7 days)". → `useAddIssueTodo`. Toast "To-Do added" with action "View" → `revealElement("todo-" + todo.id, "todos")`.

## To-Dos: implementation notes
- Data: `useTodos(teamId)` (all To-Dos; open ones are those with `done_at === null`, in API order = due date; done ones in API order = most recently done first), `useTodoCompletion(teamId)`, `useTeam(teamId)`.
- Header: title "To-Dos", icon `ListTodoIcon`, meta = completion text per design §4 ("Last week (<formatWeekRange(week_start)>): 9 of 10 done · 90%" + a small badge: `CheckIcon` "meets 90% target" green or `XIcon` "below 90% target" red; `completion === null` → "Last week (…): no To-Dos were due"). `actions` = Tabs `Open · n` / `Done · n`.
- `TodoRow` (`<li id={"todo-" + id} data-change-key={id}>`): line 1 checkbox (writers) or a read-only `CircleCheckIcon`/`CircleIcon` (observers), title (wraps), and on the right "Overdue" (`Badge variant="destructive"` with `TriangleAlertIcon`) for open overdue ones, or `Done <formatDateTime(done_at, tz)>` for done ones. Line 2: `owner.name · Due <formatPlainDate(due_date, { weekday: true })>` and, if `source_issue`, a chip `↳ <title>` (button → `revealElement("issue-" + id, "issues")`).
- Checkbox: shadcn `Checkbox` (Base UI), `aria-label` "Mark ‘<title>’ done" / "Mark ‘<title>’ not done". Shows `variables.done` while its mutation is pending (optimistic via variables), else `done_at !== null`. → `useSetTodoDone(teamId).mutate({ todoId, done })`. After marking done: `toast("Marked done", { description: title, action: { label: "Undo", onClick: () => mutate({ todoId, done: false }) } })`. Un-done: no toast. Error → `toast.error("Couldn't update the To-Do", { description: errorMessage(error) })`.
- Live highlight on the visible list (id → `` `${done_at}|${title}` ``).
- States: loading skeleton (5 rows), error "Couldn't load To-Dos" + retry, empty per design §6. The completion meta has its own tiny skeleton (`Skeleton h-4 w-48`) and on error just shows nothing.

## Acceptance (run in `web/`, all must pass; paste the tail of each in your report)
```
npm ci
npm run typecheck
npm run lint
npm test
npm run build
```
Also: no `any`, no `console.log`, no hard-coded team/user ids or dates (everything comes from the API), no colour-only status.

## Final report
Files changed; how each dialog validates and reports server errors; how 412 and 409 are handled; anything you couldn't do; "Deviations / choices".
