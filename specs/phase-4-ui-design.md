# Phase 4 UI design: the Meeting page

Decided by the orchestrator. Workers build exactly this; where it is silent, follow `specs/phase-3-ui-design.md` (same building blocks, same tone).

**Goal: readable under time pressure.** One glance tells you which section you are in, how much time is left, and what to do next. One primary action at a time.

## 0. Routes and data (already built, don't change)
- One URL per meeting: `/teams/[teamId]/meetings/[meetingId]` (`meetingPath(teamId, meetingId)` in `lib/routes.ts`). `page.tsx` renders `<MeetingRoom>` while `meeting.status === "active"` and `<MeetingSummaryView>` once it is `"ended"`. When the facilitator ends the meeting, every open browser switches to the summary by itself.
- Opening a running meeting joins it (`useJoinOnOpen` in the page). The room receives `isJoining`, `joinError`, `onRetryJoin`.
- Hooks: `lib/queries/meetings.ts` (`useActiveMeeting`, `useMeeting`, `useMeetingSummary`, `useStartMeeting`, `useAdvanceMeeting`, `useRateMeeting`, `useEndMeeting`, `runningMeetingId`). The SSE hook already keeps them fresh.
- Timer: `lib/meeting-clock.ts`: `useSectionClock(meeting, receivedAt)` → `{ elapsedSeconds, plannedSeconds, remainingSeconds, overSeconds, tone: "normal" | "ending" | "over" }`; `formatClock(seconds)` → "4:59"; `formatMinutes(seconds)` → "5 min". The server owns the timer; never compute it from `Date.now()` against server times yourself.
- Formatting: `lib/format.ts` (`formatTime` → "9:00 AM CST", `formatDateTime`, `formatPlainDate`, `formatWeek`, `formatWeekRange`, `formatScore`, `roleLabel`, `initials`, `timeZoneLabel`).
- Colour tokens: `text-status-on-track-foreground` (green), `text-status-ending-foreground` + `bg-status-ending` (amber, the last minute), `text-status-off-track-foreground` + `bg-status-off-track` (red, over time), `text-status-pending-foreground` (grey).

## 1. Team page banner (`components/team/meeting-banner.tsx`, in the title row's right side)
```
  Leadership                                                         [▶ Start meeting]          ← writer, no meeting running
  Acme Logistics · Wednesday, Nov 11 · Times in Central Time

  Leadership                      ┌ ● Meeting in progress · IDS · 42:17 left        [Join meeting →] ┐   ← anyone, meeting running
  Acme Logistics · …              │   Facilitated by Blake Brooks                                     │
                                  └──────────────────────────────────────────────────────────────────┘
```
- No meeting, writer: `<Button>` with `PlayIcon`, text **"Start meeting"**. Click → `useStartMeeting(teamId).mutate()`; while pending: spinner, disabled. Success → `router.push(meetingPath(teamId, meeting.id))`. 409 with `runningMeetingId(error)` → `toast.info("A meeting is already running", { description: "Taking you there." })` and push to that id. Other errors → `toast.error("Couldn't start the meeting", { description: errorMessage(error) })`.
- No meeting, observer: nothing.
- Loading: nothing (no skeleton; the title row must not jump). Error: nothing (the page still works; the next SSE `hello` refetches it).
- Meeting running (anyone, observers included): a compact bordered box (`rounded-lg border bg-card px-3 py-2`, `flex items-center gap-3`). Left: a green dot (`size-2 rounded-full bg-status-on-track-foreground`, `motion-safe:animate-pulse`), then line 1 `"Meeting in progress · <section title> · <timer>"` (`text-sm font-medium`), line 2 `"Facilitated by <name>"` (`text-xs text-muted-foreground`). The timer uses `useSectionClock(meeting, query.dataUpdatedAt)` and shows `"<m:ss> left"`, or `"<m:ss> over"` in the red text colour when over. Right: a `Link` styled as `<Button size="sm">`, text **"Join meeting"** with `ArrowRightIcon`, or **"Open meeting"** if the viewer is already in `attendees`. It goes to `meetingPath`.
- The box is `role="status"` with `aria-label="Meeting in progress"`; the ticking time inside it is `aria-hidden` and a static sr-only text gives the section instead (screen readers must not hear every second).

## 2. Live meeting (`components/meeting/meeting-room.tsx` and friends), ≥ lg
```
┌ yet-another-EOS │ Leadership ▾                                              ● Live   (BB) Blake Brooks ▾ ┐
└───────────────────────────────────────────────────────────────────────────────────────────────────────────┘
 ┌ RAIL (w-72, sticky top-20) ───┐  ┌ SECTION (fills the rest) ──────────────────────────────────────────────┐
 │ Level 10 Meeting               │  │ Scorecard                                          Section 1 of 3     │
 │ Leadership · started 9:00 AM   │  │ Review the week of Nov 2. Off track? Make it an Issue.                │
 │                                │  │ ┌ Scorecard (the Team page section, unchanged) ─────────────────────┐ │
 │ ① Scorecard          5 min  ●  │  │ │                                                                   │ │
 │ ┌───────────────────────────┐  │  │ └───────────────────────────────────────────────────────────────────┘ │
 │ │   3:12                    │  │  └───────────────────────────────────────────────────────────────────────┘
 │ │   left of 5:00            │  │
 │ │   ▓▓▓▓▓▓▓▓░░░░░            │  │
 │ └───────────────────────────┘  │
 │ ② IDS                60 min    │
 │ ③ Conclude           10 min    │
 │                                │
 │ [ Next: IDS  → ]  (facilitator)│   ← or "Facilitated by Blake Brooks" for everyone else
 │                                │
 │ Attendees · 4                  │
 │ (BB) Blake Brooks  Facilitator │
 │ (AA) Avery Admin   Admin       │
 │ (EE) Ellis Evans   Observer    │
 │                                │
 │ End meeting       (facilitator)│
 └────────────────────────────────┘
```
Layout: `grid gap-5 lg:grid-cols-[18rem_minmax(0,1fr)]`. The rail is a card (`rounded-xl border bg-card`), `lg:sticky lg:top-20 lg:self-start` so the timer never scrolls away.

### 2.1 Rail, top to bottom
1. **Title**: `h1` "Level 10 Meeting" (`text-lg font-semibold`), then `"<team name> · started <formatTime(started_at, tz)>"` (`text-xs text-muted-foreground`).
2. **Agenda**: an `<ol aria-label="Agenda">` of the three `meeting.agenda` items in order. Each row: a number circle, the title, and `formatMinutes(planned_seconds)` on the right (`text-xs text-muted-foreground tabular-nums`).
   - Done (before the current one): a `CheckIcon` replaces the number, the text is muted.
   - Current: `aria-current="step"`, `font-medium`, a tinted background (`bg-muted`), and the **timer block** right under it (2.2).
   - Upcoming: normal text.
3. **Primary action** (full width, `size="lg"`):
   - Facilitator in Scorecard → **"Next: IDS"**; in IDS → **"Next: Conclude"** (both with `ArrowRightIcon`). Click → `useAdvanceMeeting.mutate({ meetingId, fromSection: meeting.section })`. No confirmation (it is fast and the agenda is the undo: there is none, so the label names where it goes). Disabled with a spinner while pending.
   - Facilitator in Conclude → **"End meeting"** (`variant="default"`), which opens the confirmation (2.5).
   - Everyone else: no button; a muted line `"Facilitated by <name>"` with `MicIcon`, and under it `"Only the facilitator can move the meeting on."` (`text-xs`).
4. **Attendees**: heading `"Attendees · <n>"` (`text-xs font-medium uppercase tracking-wide text-muted-foreground`), then `<ul aria-label="Attendees">` in API order (join time). Row: `Avatar size="sm"` with `initials(name)`, the name (`text-sm`, truncate), `"(you)"` for the viewer, and on the right a `Badge`: **"Facilitator"** (`variant="default"`) for the facilitator, else `roleLabel(role)` (`variant="secondary"`, `"outline"` for observers). New attendees flash with `useChangeHighlight` (key = user id, signature = id).
5. **End meeting early** (facilitator only, and only when not in Conclude): a `variant="ghost" size="sm"` button **"End meeting"** with `SquareIcon`, `text-muted-foreground`, at the bottom. Opens the same confirmation.

### 2.2 Timer block (the most important thing on the page)
- Big number: `text-5xl font-semibold tabular-nums tracking-tight`. Normal → `formatClock(remainingSeconds)` and under it `"left of <formatClock(plannedSeconds)>"`. Over → `"+" + formatClock(overSeconds)` and under it **"over time"**.
- Colour by `tone`: normal = `text-foreground`; ending = `text-status-ending-foreground` on `bg-status-ending`; over = `text-status-off-track-foreground` on `bg-status-off-track`. The block is `rounded-lg px-3 py-3`, and the background tint carries the state together with the words ("left" / "over time"), never colour alone.
- A thin bar under it (`h-1.5 rounded-full bg-muted`, inner bar width = `min(elapsed / planned, 1)`, colour follows the tone, `transition-[width] duration-1000 ease-linear`; no transition under `prefers-reduced-motion`).
- Accessibility: the block is `role="timer"` with `aria-live="off"` and an `aria-label` like "Scorecard timer, 3 minutes left" that is **rounded to whole minutes**, so it doesn't change every second. A separate visually hidden `aria-live="polite"` region says "Scorecard is over time" once, when `tone` becomes `over`, and `"Now in <section title>"` when the section changes.
- Over time never advances anything: it only changes how the timer looks.

### 2.3 Section area
- Header: `h2` with the section title (`text-xl font-semibold`), on the right `"Section <n> of 3"` (`text-sm text-muted-foreground`); a one-line hint under it (`text-sm text-muted-foreground`):
  - Scorecard: `"Review the week of <formatWeek(scorecard_week)>. Off track? Make it an Issue."`
  - IDS: `"Work the Issues from the top: identify, discuss, solve. Add To-Dos for follow-up."`
  - Conclude: `"Recap the new To-Dos, then rate the meeting from 1 to 10."`
- When the section changes: scroll the window to the top (`behavior: "smooth"`, `"auto"` under reduced motion) and move focus to the section `h2` (`tabIndex={-1}`, no focus ring on it), so keyboard and screen-reader users land in the new section.
- **Scorecard**: `<ScorecardSection teamId={team.id} />` as is.
- **IDS**: `grid gap-5 xl:grid-cols-12`: `<IssuesSection teamId={team.id} />` (`xl:col-span-8`) and the **This meeting** card (`xl:col-span-4`, 2.4).
- **Conclude**: `grid gap-5 xl:grid-cols-12`: the **This meeting** card (`xl:col-span-7`) and the **Rate this meeting** card (`xl:col-span-5`, 2.6).

### 2.4 "This meeting" card (`SectionCard`, title "This meeting", icon `ListChecksIcon`)
Shows what the meeting produced so far, live:
- **To-Dos added · n**: `useTodos(team.id)` filtered to `Date.parse(created_at) >= Date.parse(meeting.started_at)`, oldest first. Row (`divide-y`, `px-4 py-2.5`): title (`text-sm`), meta `"<owner> · Due <formatPlainDate(due_date, { weekday: true })>"` and, if `source_issue`, `" · ↳ <source_issue.title>"` (`text-xs text-muted-foreground`, truncate). Empty: `"No To-Dos yet. Add them from an Issue with Add To-Do."` (`text-sm text-muted-foreground px-4 py-3`).
- **Issues solved · n**: `useIssues(team.id, "solved")` filtered to `solved_at >= started_at`, oldest first. Row: title, meta `"Solved <formatTime(solved_at, tz)>"`. Empty: `"None yet."`
- Both lists flash new rows with `useChangeHighlight`. Loading: two `Skeleton h-10` rows each. Error: `ErrorState` "Couldn't load this meeting's To-Dos" with retry (compact).
- Sub-headings are `h3` (`text-xs font-medium uppercase tracking-wide text-muted-foreground px-4 pt-3`).

### 2.5 End-meeting confirmation (`AlertDialog`)
- Title **"End the meeting for everyone?"**. Description: `"Everyone moves to the summary, and ratings can't change after this. <r> of <w> attendees have rated."` (`w` = attendees whose role isn't observer; `r` = `ratings.length`). Outside Conclude, add: `"You're ending early, in <section title>."`
- Buttons: `AlertDialogCancel` "Keep going", `AlertDialogAction` **"End meeting"** (`variant="destructive"`). While pending: spinner, both disabled, the dialog stays open. Success → close (the page turns into the summary by itself). Error → `toast.error("Couldn't end the meeting", { description })`, dialog stays open.

### 2.6 "Rate this meeting" card (`SectionCard`, title "Rate this meeting", icon `StarIcon`, meta `"Average <x.x> · <r> of <w> rated"` or `"No ratings yet"`)
- **Your rating** (viewer can write **and** is an attendee): label "Your rating" (`text-sm font-medium`), then a row of ten buttons 1–10 (`grid grid-cols-10 gap-1`, each `h-10 tabular-nums`, `variant="outline"`; the selected one `variant="default"`). The group is `role="radiogroup"` with `aria-label="Your rating"`; each button `role="radio"`, `aria-checked`, accessible name `"Rate <n>"`; arrow keys are optional (Tab + Enter is enough). Click → `useRateMeeting.mutate({ meetingId, rating })`. Selected = the pending mutation's `variables.rating` while pending, else the viewer's entry in `meeting.ratings`. Under it: `"You can change it until the meeting ends."` (`text-xs text-muted-foreground`). Errors → `toast.error("Couldn't save your rating", { description })`.
- Observers: instead of the buttons, `"Observers don't rate meetings."` (`text-sm text-muted-foreground`).
- **Ratings list** (`<ul aria-label="Ratings">`): every attendee who isn't an observer, in attendee order: name, then the rating (`text-sm font-semibold tabular-nums`) or `"Not rated yet"` (`text-xs text-muted-foreground`). New/changed ratings flash (key = user id, signature = rating).
- The average comes from `meeting.average_rating` (server-rounded half up), shown with one decimal (`toFixed(1)`). Never average on the client.

### 2.7 States inside the room
- Join pending: nothing extra (the page is usable right away). Join failed: an `Alert` (`variant="destructive"`) at the top of the section area: `"You haven't joined this meeting: <message>"` with an outline `Button size="sm"` **"Try again"** → `onRetryJoin`.
- The SSE connection indicator in the header already shows Live / Reconnecting; the room adds nothing for that.
- Observer: the sections already hide their write actions. Add the same observer `Alert` as the Team page above the section: "You're observing. You can follow along but can't change anything or rate."

## 3. Below lg (tablets, phones)
The rail stops being sticky and stacks above the section, compacted: title line; the agenda as a horizontal 3-step row (`grid grid-cols-3`, each step shows number/check + title; the current one is tinted); the timer block full width; the primary action full width; attendees as an `AvatarGroup` of up to 6 avatars + `"+n"` with the names in a `Tooltip`. "End meeting" (early) stays a ghost button under the primary action. Section content follows.

## 4. Summary (`components/meeting/meeting-summary.tsx`), max width 1280 px
```
 ← Leadership

 Meeting summary                                                               ┌──────────┐
 Wednesday, Nov 11 · 9:00 – 10:15 AM CST · Facilitated by Blake Brooks         │   8.3    │
 Saved when the meeting ended; later edits don't change it.                    │ average  │
                                                                               │ 4 rated  │
                                                                               └──────────┘
 ┌ Scorecard · week of Nov 2 ─────────────────────────────────────────────────────────────┐
 │ Measurable              Owner            Score       Status                            │
 │ New deals closed        Blake Brooks     9           ✗ Off track                       │
 │ Cash on hand ($k)       Dana Diaz        —           ✗ Off track (no score)            │
 └────────────────────────────────────────────────────────────────────────────────────────┘
 ┌ Issues solved · 1 ─────────────────────────┐  ┌ To-Dos created · 1 ─────────────────────┐
 │ Payroll runs, week of Oct 26               │  │ Set payroll reminder                    │
 │ "Bank holiday moved the run; added a       │  │ Casey Cho · Due Wed, Nov 11             │
 │  reminder." · Solved 9:40 AM CST           │  │                                         │
 └────────────────────────────────────────────┘  └─────────────────────────────────────────┘
 ┌ Attendees and ratings · 5 ─────────────────────────────────────────────────────────────┐
 │ (AA) Avery Admin   Admin          8                                                     │
 │ (DD) Dana Diaz     Team member    Didn't rate                                           │
 │ (EE) Ellis Evans   Observer       —  (observers don't rate)                             │
 └────────────────────────────────────────────────────────────────────────────────────────┘
```
- Data: `useMeetingSummary(team.id, meetingId)` (frozen; render only what it returns, no other queries). Time zone: `team.context.timezone`.
- Back link: `"← <team name>"` (`Link` to `teamPath`, `text-sm text-muted-foreground hover:text-foreground`, `ArrowLeftIcon`).
- Header: `h1` "Meeting summary"; line `"<formatPlainDate of the company-time date of started_at, { weekday: true }> · <formatTime(started_at)> – <formatTime(ended_at)> · Facilitated by <name>"`. For the date, use `formatInstantDate`-style company-time logic, never slice the ISO string (add a tiny local helper with `Intl.DateTimeFormat(…, { timeZone, weekday: "long", month: "short", day: "numeric" })` if needed). Then the muted note `"Saved when the meeting ended; later edits don't change it."`
- Rating box (right of the header, `rounded-xl border px-5 py-3 text-center`): `rating` with one decimal (`text-3xl font-semibold tabular-nums`), `"average"`, `"<ratings.length> rated"`; `rating === null` → `"—"` and `"No ratings"`.
- Scorecard card (`SectionCard`, title `"Scorecard · week of <formatWeek(scorecard_week)>"`, icon `GaugeIcon`): a plain table (`Table` from `components/ui/table`): Measurable (name + `(<unit>)` muted), Owner, Score (`formatScore(value)`, `"—"` when null, right-aligned `tabular-nums`), Status (`MeasurableStatusIcon` + text "On track"/"Off track"/"Pending"; add `" (no score)"` when value is null and status is off track).
- Issues solved / To-Dos created: two `SectionCard`s side by side (`lg:grid-cols-2`), rows as in 2.4 (the note in quotes, `whitespace-pre-wrap`, `text-sm`). Empty: `"No Issues were solved in this meeting."` / `"No To-Dos were created in this meeting."`
- Attendees and ratings: `SectionCard`; rows = `attendees` in the order given: avatar, name, `roleLabel` badge, and the rating from `ratings` (by `user_id`), `"Didn't rate"`, or for observers `"—"` with sr-only "observers don't rate". Mark the facilitator with a "Facilitator" badge.
- Loading: header skeleton + three card skeletons. Error: `ErrorState` "Couldn't load the summary" with retry. 409 (summary not frozen yet; only possible in a race): show `LoadingState` "Saving the summary…" and refetch once after 1 s.

## 5. Motion (from `emil-design-eng`; this is a high-pressure work tool)
- No entrance animations for sections, rows or cards. Section changes swap instantly (the scroll + focus move is the transition).
- The only animations: the timer bar width (linear, 1 s, matches the tick), the pulsing dot in the banner (`motion-safe` only), and the existing live-change highlight on rows.
- The big number never animates (no NumberFlow on the timer: it changes every second).

## 6. Toasts
| Event | Toast |
|---|---|
| Start meeting failed | `toast.error("Couldn't start the meeting", …)`; 409 → `toast.info("A meeting is already running", …)` + navigate there |
| Advance failed (not 409) | `toast.error("Couldn't move to the next section", { description })`. A 409 means someone already advanced: no toast, the state arrives by itself |
| Rating failed | `toast.error("Couldn't save your rating", …)` |
| End failed | `toast.error("Couldn't end the meeting", …)` |
| Successes | none (the screen itself changes for everyone) |

## 7. Accessible names the E2E test relies on (keep them exact)
Buttons: "Start meeting", "Join meeting", "Open meeting", "Next: IDS", "Next: Conclude", "End meeting" (the rail button and the dialog action), "Keep going", "Rate 1" … "Rate 10", "Try again". Regions: the agenda `ol` "Agenda" with `aria-current="step"` on the current item; `role="timer"`; `h2` = current section title; summary `h1` "Meeting summary".
