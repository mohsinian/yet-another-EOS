# Phase 3 UI design: the Team page

The orchestrator made these decisions (checked against `emil-design-eng`, `pick-ui-library` and the brief §2.5). Workers implement them; they don't redesign. Each section is also reused on the Meeting page in Phase 4, so it takes `teamId` and reads everything else from hooks.

Principles: a calm, dense work tool (D11). Status is never shown by colour alone (icon + text). Every action is one click from where you look at the data. Observers see the same page with the actions removed and one sentence that says why. Times are company time (Central), labelled with CST/CDT.

## 1. Page layout (`/teams/[teamId]`, max width 1280 px)

```
┌ yet-another-EOS │ Leadership ▾                                   ● Live   (BB) Blake Brooks  Team member ▾ ┐
└───────────────────────────────────────────────────────────────────────────────────────────────────────────┘
  Leadership                                                                     (Phase 4: Start meeting / Join)
  Acme Logistics · Thursday, Nov 12 · Times in Central Time
  ┌ ⓘ You're viewing as an Observer. You can see everything but can't make changes. ┐   ← observers only
  └──────────────────────────────────────────────────────────────────────────────────┘

  ┌ Scorecard ── last 13 weeks ─────────────────────────────────────────── full width ┐
  └────────────────────────────────────────────────────────────────────────────────────┘
  ┌ Issues ──────────────────────────────────────┐  ┌ To-Dos ───────────────────────────┐
  │                       (7 of 12 columns)       │  │               (5 of 12 columns)    │
  └───────────────────────────────────────────────┘  └────────────────────────────────────┘
  ┌ Rocks · Q4 2026 ────────────────────────────────────────────────────── full width ┐
  └────────────────────────────────────────────────────────────────────────────────────┘
```
- Below the `lg` breakpoint everything stacks in one column, in the same order.
- Every section is a `SectionCard` (already built: `web/src/components/team/section-card.tsx`): header row = icon, title, a muted meta text, right-aligned actions; then the body. Sections load and fail **independently** (one failing shows its own error with Retry; the others still work).
- A team the user can't open (403/404 from `GET /api/teams/{id}`): the existing "You don't have access to this team" error with a link back to their first team. The server enforces this; the page just explains it.

## 2. Scorecard

```
┌ ◔ Scorecard   Last 13 weeks · goal status for each week                                                    ┐
│ Measurable                 Goal  │ Aug 17 │ Aug 24 │ … │ Oct 19 │ Oct 26 │▌Nov 2 ▐│ Nov 9   │
│                                  │        │        │   │        │        │▌Last   ▐│ This    │
│                                  │        │        │   │        │        │▌closed ▐│ week    │
│ New deals closed           ≥ 10  │  12 ✓  │  11 ✓  │ … │  12 ✓  │   9 ✗  │▌ 8 ✗ ⚑ ▐│   – ◷   │
│ Blake Brooks · count             │        │        │   │        │        │▌       ▐│         │
│ Customer churn             ≤ 3   │ 2.1 ✓  │ 2.5 ✓  │ … │ 2.4 ✓  │ 2.6 ✓  │▌ 3 ✓   ▐│   – ◷   │
│ Casey Cho · %                    │        │        │   │        │        │▌       ▐│         │
│ Cash on hand               ≥ 500 │ 510 ✓  │ 495 ✗  │ … │   – ✗  │ 525 ✓  │▌ – ✗ ⚐ ▐│ 520 ✓   │
│ Dana Diaz · $k                   │        │        │   │        │        │▌       ▐│         │
└─────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
  ✓ on track (green tint)   ✗ off track (red tint)   ◷ pending (grey)   – no score
  ⚑ = an open Issue exists for this cell (everyone sees it)   ⚐ = "Make it an Issue" button (writers, off-track cells)
```
- Columns oldest → newest. The first column (name + owner/unit, two lines) and the Goal column are sticky on horizontal scroll. On load the table is scrolled to the right end so the newest weeks are visible.
- The **last closed week** column is highlighted (light primary tint on the header and a left/right rule) and its header says "Last closed". The current week's header says "This week". Week headers use `formatWeek` ("Nov 2"); a tooltip shows the full range ("Nov 2–8").
- Cell = value + status icon, right-aligned, tabular digits, tinted background by status. An empty closed week shows "–" with the off-track styling and the tooltip "No score: a closed week without a score is off track". An empty current week shows "–" with a clock icon, tooltip "Pending: this week isn't over yet".
- Screen readers: each cell button has an `aria-label` like "New deals closed, week of Nov 2: 8, off track. Edit score".

**Editing (writers).** Click a cell (or focus it and press Enter) → the cell becomes a text input of the same size, pre-filled and fully selected.
- **Enter** saves and opens the same week in the next row (so a whole week can be typed top to bottom: `8 ⏎ 3.1 ⏎ 4.5 ⏎ …`). On the last row Enter just saves.
- **Esc** cancels. **Blur** (clicking elsewhere, Tab) saves if the value changed.
- An empty input clears the score (allowed; the API deletes it).
- Invalid input (`parseScoreInput` fails): red ring and the message in a small bubble under the input; Enter does nothing until it's fixed or Esc.
- While saving: the new value is shown in muted text with a tiny spinner in place of the status icon. No layout shift. On success the cell shows the server's value and status. On error: toast with the message, the cell goes back to the old value.
- No animation on any of this (it's keyboard-driven and repeated many times).

**Lost-update protection (bonus item, the API already supports it).** A save sends `If-Match` with the version the cell had when editing started. On 412 the cell shows the other person's value and a toast says: "Someone else changed this score to 9." with the action **"Use my 8"** (re-sends without `If-Match`, i.e. last save wins on purpose).

**Make it an Issue (writers, off-track cells without an open Issue).** A small flag-plus icon button at the cell's top-right corner, visible on row hover or keyboard focus, and **always visible in the last-closed-week column** (that's where the meeting uses it). One click creates the Issue; no confirm step because the action is idempotent and it's what the meeting does many times.
- 201 → toast "Issue created" with the title as description and the action **"View"** (scrolls to the Issue and highlights it).
- 200 (someone already made it) → toast "Already an Issue" with the same "View".
- The cell then shows the ⚑ marker (from the refreshed scorecard).
**Open-Issue marker (everyone).** ⚑ in primary colour at the same corner; tooltip "Open Issue: <title>". Click → scroll to the Issue and highlight it.

**Observers:** cells are plain text (no button, no input, no flag-plus); the ⚑ marker still works.

## 3. Issues

```
┌ ⚠ Issues                                   [ Open · 5 | Solved · 2 ]   [+ New Issue] ┐
│ 1  Two key accounts at risk                                          Priority [ 5 ▾ ] │
│    Blake Brooks · Oct 14                                     [Add To-Do]   [Solve]    │
│ 2  Hiring pipeline is slow                                           Priority [ 5 ▾ ] │
│    Casey Cho · Oct 20                                        [Add To-Do]   [Solve]    │
│ 3  New deals closed, week of Nov 2                                   Priority [ 4 ▾ ] │
│    Blake Brooks · Nov 9 · ⚑ New deals closed · week of Nov 2   [Add To-Do]   [Solve]   │
│ 4  Support coverage on weekends                                      Priority [ 3 ▾ ] │
│ 5  Idea: quarterly customer survey                                   Priority [ – ▾ ] │
└──────────────────────────────────────────────────────────────────────────────────────┘
Solved tab:
│ Payroll runs, week of Oct 26                                   Solved Nov 4, 9:40 AM CST │
│ Casey Cho · ⚑ Payroll runs · week of Oct 26                                              │
│ "Bank holiday moved the run; added a reminder."                            [Add To-Do]   │
```
- Tabs: Open (default) and Solved, with counts. Open is in Issue order exactly as the API returns it (never re-sort on the client); the number on the left is the position. Solved is newest first, showing solved time and the full note (wrapping).
- Two-line rows: title on line 1 (wraps; never truncated, it's the content), meta on line 2: owner · created date (tooltip: full date-time) · source chip when the Issue came from the Scorecard. The source chip scrolls to the Scorecard.
- **Priority** is a Select (Base UI via shadcn) on every open row. Options: "5 · highest", "4", "3", "2", "1 · lowest", "No priority". The trigger shows just the number or "–", with `aria-label="Priority"` and a tooltip "Priority: 5 is highest". Changing it saves at once (with `If-Match`); the list re-orders when the refetch arrives. On 412: toast "Someone else changed the priority to 3." with **"Use mine (5)"**. On 409 (solved meanwhile): toast with the server's message.
- Row actions: **Add To-Do** and **Solve** as small outline buttons (visible, not hidden in a menu: IDS uses them constantly). Solved rows have **Add To-Do** only.
- New/changed rows from anyone flash a soft highlight for 1.5 s (see §7).

**New Issue dialog**
```
┌ New Issue ───────────────────────────────┐
│ Title                                     │
│ [ What's the issue?                     ] │
│ Priority (optional)                       │
│ [ No priority ▾ ]                         │
│ Owner: you (Blake Brooks)                 │
│                   [Cancel] [Create Issue] │
└───────────────────────────────────────────┘
```
**Solve dialog**
```
┌ Solve Issue ─────────────────────────────┐
│ Two key accounts at risk                  │
│ Resolution note                           │
│ [ What did the team decide?             ] │
│ [                                       ] │
│ Solved Issues can't be reopened.          │
│                    [Cancel] [Solve Issue] │
└───────────────────────────────────────────┘
```
**Add To-Do dialog**
```
┌ Add To-Do ───────────────────────────────┐
│ From Issue: Two key accounts at risk      │
│ Title  [ What needs to happen?          ] │
│ Owner  [ Blake Brooks ▾ ]                 │
│ Due    Wed, Nov 18 (in 7 days)            │
│                      [Cancel] [Add To-Do] │
└───────────────────────────────────────────┘
```
- Forms use react-hook-form + zod with the API's limits: title 1–200 chars after trim, note 1–2000. Errors show under the field on submit (then live). A character counter appears near the limit (from 180 / 1800).
- Owner options = `team.owner_candidates` (Admins and Team Members); default = the signed-in user when they're a candidate, else empty (required).
- Due preview = `addDays(team.context.today, 7)` formatted with the weekday. The server computes the real date; this is only a preview.
- Submit button shows a spinner while pending and the dialog stays open; success closes it and toasts ("Issue created", "Issue solved", "To-Do added"). Server errors (422 etc.) show as a form-level message inside the dialog, not a toast.
- Enter submits (the textarea uses Ctrl/Cmd+Enter). Focus starts in the first field. Dialog motion is shadcn's default (100 ms fade/zoom), unchanged.

## 4. To-Dos

```
┌ ☑ To-Dos    Last week (Nov 2–8): 9 of 10 done · 90%  ✓ meets 90% target   ┐
│ [ Open · 4 | Done · 9 ]                                                     │
│ ☐ Publish hiring ad                                            ⚠ Overdue    │
│   Casey Cho · Due Sun, Nov 1                                                │
│ ☐ Set payroll reminder                                         ⚠ Overdue    │
│   Casey Cho · Due Wed, Nov 11 · ↳ Payroll runs, week of Oct 26              │
│ ☐ Prep Q1 planning agenda                                                   │
│   Dana Diaz · Due Fri, Nov 13                                               │
└─────────────────────────────────────────────────────────────────────────────┘
Done tab:
│ ☑ Vendor contract renewal                                   Done Nov 9, 12:01 AM CST │
│   Dana Diaz · Due Sun, Nov 8                                                          │
```
- Header meta = last closed week's completion: "Last week (Nov 2–8): 9 of 10 done · 90%" plus a badge "✓ meets 90% target" (green) or "✗ below 90% target" (red). Zero due: "Last week (…): no To-Dos were due".
- Tabs Open (due date order) and Done (most recently done first), both from one `status=all` query.
- Overdue: a red "Overdue" badge with an icon (not colour alone). Source Issue: a "↳ <Issue title>" chip.
- Checkbox (writers) marks done / undone. The checkbox flips immediately (from the mutation's variables) and the row moves tabs when the refetch arrives. Toast "Marked done" with **Undo**. Observers see a read-only check icon instead of a checkbox.
- Checkbox label for screen readers: "Mark ‘Publish hiring ad’ done" / "Mark ‘…’ not done".

## 5. Rocks (read-only for everyone)

```
┌ ◎ Rocks   Q4 2026                                                                       ┐
│ ▸ Launch partner portal         Blake Brooks   ✗ Off track   ████░░░░░░░  33%            │
│     Set as on track · off track because a milestone is past due                         │
│ ▾ Hire VP of Sales              Casey Cho      ✗ Off track   █░░░░░░░░░░  13%            │
│     ✓ Job description approved                                    Sat, Oct 10            │
│     ○ Shortlist of 5                              ⚠ Past due      Tue, Nov 10            │
│     ○ First interviews                                            Fri, Nov 20            │
│ ▸ ERP migration                 Dana Diaz      ✓ Complete    ███████████ 100%            │
└──────────────────────────────────────────────────────────────────────────────────────────┘
```
- Accordion (shadcn, Base UI), several open at once, all closed by default. Trigger row: title, owner, status badge (icon + text: on track green, off track red, complete primary), progress bar with the % as text.
- When `status != set_status`, a muted line under the title explains it ("Set as on track · off track because a milestone is past due").
- Panel: milestones (done ✓ / not done ○, title, due date with weekday, "Past due" badge). No milestones: "No milestones."
- The accordion's height transition is the installed default; nothing else animates.

## 6. States (every section)
| State | What shows |
|---|---|
| Loading | A skeleton with the section's real shape (header + 4–5 rows; the scorecard skeleton is a grid) so nothing jumps |
| Error | `ErrorState` inside the card: "Couldn't load the Scorecard" + the message + Retry |
| Empty | Scorecard: "No Measurables yet" · Issues open: "No open Issues. Add one, or use Make it an Issue on an off-track score." · Issues solved: "No solved Issues yet." · To-Dos open: "Nothing open." · To-Dos done: "Nothing done yet." · Rocks: "No Rocks this quarter." |
| Observer | Banner under the page title; all write controls removed (not disabled) |

## 7. Motion (from `emil-design-eng`; less is more in a work tool)
- **Live-change highlight:** when an Issue or To-Do row appears, or a score cell's value changes, because of a refetch (not on first load), its background fades from `primary/10` to transparent over 1.5 s (`ease-out`). This is the one "someone else just changed this" signal, which matters most in the meeting. Plain colour fade, so it stays under reduced motion.
- It's already built: `web/src/lib/change-highlight.ts` (`useChangeHighlight`, `revealElement`, `flashElement`).
- Buttons: keep the installed press feedback (a 1 px nudge on `:active`); don't add another. Dialogs, selects, accordion: the installed defaults. Progress bar width: `transition-[width] 300ms ease-out`.
- Nothing animates on keyboard actions (editing cells, typing). No staggered list entrances, no layout animation.

## 8. Toasts (Sonner, already mounted)
| Event | Toast |
|---|---|
| Score saved | none (the cell itself shows it) |
| Score save failed | `toast.error("Couldn't save the score", { description: message })` |
| 412 conflict (score / priority) | `toast.warning("Someone else changed …", { action: { label: "Use my …", onClick: retry without If-Match } })` |
| Make it an Issue | `toast.success("Issue created" / "Already an Issue", { description: title, action: View })` |
| Issue created / solved, To-Do added | `toast.success(...)` |
| To-Do done | `toast("Marked done", { action: Undo })`; un-done: no toast |
| 403 | the server's message (e.g. "Observers can't make changes") |
| Network | "Can't reach the server. Check your connection." |

## 9. Small fix carried over from Phase 1
On `/login` the role badges don't line up (team names vary in width). Put the team names on a second line under the user's name, so the badges sit in one column.

## 10. Building blocks (both UI workers use exactly these, so the halves match)
| Thing | Use |
|---|---|
| Section frame | `SectionCard` (`components/team/section-card.tsx`). Tabs go in its `actions` slot, left of the primary button |
| List rows | `<ul className="divide-y">`, each row `px-4 py-2.5`; line 1 `text-sm`, line 2 (meta) `text-xs text-muted-foreground`, parts joined with ` · ` |
| Row actions | `<Button variant="outline" size="sm">` (e.g. Add To-Do, Solve) |
| Section primary action | `<Button size="sm">` with a lucide `PlusIcon` (e.g. New Issue) |
| Tabs in a header | shadcn `Tabs` + `TabsList` + `TabsTrigger`, label + count (`Open · 5`) |
| Status text | lucide icon (size 3.5) + text; green `text-status-on-track-foreground`, red `text-status-off-track-foreground`, grey `text-status-pending-foreground`; tints `bg-status-*` (tokens in `globals.css`) |
| Badges | shadcn `Badge`: `destructive` for Overdue / Past due / Off track, `secondary` for neutral, `outline` for chips |
| Tooltips | shadcn `Tooltip` (Base UI): `<Tooltip><TooltipTrigger render={<button …/>}>…</TooltipTrigger><TooltipContent>…</TooltipContent></Tooltip>` |
| Loading / error / empty | `Skeleton`, `ErrorState` (with `onRetry`), `EmptyState` from `components/common/` |
| Dates and numbers | only the helpers in `lib/format.ts` (`formatPlainDate`, `formatInstantDate`, `formatWeek`, `formatWeekRange`, `formatDateTime`, `formatScore`, `formatGoal`, `addDays`, `issueSourceLabel`) |
| Highlights | `useChangeHighlight`, `revealElement` (`lib/change-highlight.ts`). DOM ids: `issue-<id>` for Issue rows, `todo-<id>` for To-Do rows; section ids `scorecard`, `issues`, `todos`, `rocks` |
| Toasts | `toast` from `sonner` (the `<Toaster />` is already mounted in the root layout) |
