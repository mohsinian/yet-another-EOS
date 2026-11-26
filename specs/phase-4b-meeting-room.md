# Spec 4b: the live meeting (room)

> **You are the implementation worker, not the orchestrator.** Ignore the orchestrator/delegation rules in `CLAUDE.md`: never run `glm-worker` or `glm-fleet`, implement everything yourself. Do not commit, push or switch branches. Never run `docker compose down`, `docker rm`, `docker volume rm` or anything that stops or removes containers or volumes.

You cannot ask questions. Where this spec is silent, follow `specs/phase-4-ui-design.md`, then `specs/phase-3-ui-design.md`; where all are silent, pick the simplest conventional option and list it under "Deviations / choices" in your final report. **Don't redesign**: the design is decided.

## Goal
Build the live Level 10 meeting exactly as drawn in `specs/phase-4-ui-design.md` §2, §3, §5, §6, §7: the rail (agenda, server-owned timer, facilitator controls, attendees), the section area (Scorecard, IDS, Conclude), the "This meeting" card, the rating card and the end-meeting confirmation. Another worker builds the summary page and the Team page banner at the same time in other files.

## Read first (in this order)
1. `specs/phase-4-ui-design.md` (the design) and `specs/phase-3-ui-design.md` §10 (building blocks).
2. `.claude/skills/emil-design-eng/SKILL.md` (interaction polish) and `.claude/skills/ask-sonner/SKILL.md` (toasts).
3. `web/AGENTS.md`: Next.js 16; check `web/node_modules/next/dist/docs/` before using a Next API you're unsure of.
4. Existing code to use, not rewrite:
   - `web/src/app/teams/[teamId]/meetings/[meetingId]/page.tsx`: renders your `MeetingRoom` with its props (read it; don't edit it).
   - `web/src/components/meeting/meeting-room.tsx`: the stub you replace. **Keep its exported `MeetingRoom` and `MeetingRoomProps` exactly** (team, meeting, receivedAt, isJoining, joinError, onRetryJoin).
   - `web/src/lib/queries/meetings.ts` (`useAdvanceMeeting`, `useRateMeeting`, `useEndMeeting`, types `MeetingState`, `MeetingSection`), `web/src/lib/meeting-clock.ts` (`useSectionClock`, `formatClock`, `formatMinutes`), `web/src/lib/queries/todos.ts` (`useTodos`), `web/src/lib/queries/issues.ts` (`useIssues`), `web/src/lib/format.ts`, `web/src/lib/api/errors.ts` (`ApiError`, `errorMessage`), `web/src/lib/change-highlight.ts` (`useChangeHighlight`).
   - Sections to reuse unchanged: `ScorecardSection`, `IssuesSection` (`web/src/components/team/`), `SectionCard`.
   - `web/src/components/ui/*`: shadcn on **Base UI**. Compose with the `render` prop (there is no `asChild`). Check each component file for its exact props (`AlertDialog`'s `open`/`onOpenChange`, `Avatar`'s `size`, `AvatarGroup`, `Tooltip`).

## Setup
The worktree has no `node_modules`. Run `npm ci` in `web/` first.

## Scope (create or edit only these)
```
web/src/components/meeting/meeting-room.tsx         replace the stub: layout, observer alert, join-error alert, section switch
web/src/components/meeting/meeting-rail.tsx         new: title, agenda, timer block, primary action, attendees, end early (≥ lg and the compact < lg form)
web/src/components/meeting/section-timer.tsx        new: the timer block (§2.2), incl. the live-region announcements
web/src/components/meeting/attendee-list.tsx        new: list (≥ lg) and avatar group (< lg)
web/src/components/meeting/end-meeting-dialog.tsx   new: §2.5
web/src/components/meeting/this-meeting-card.tsx    new: §2.4
web/src/components/meeting/rating-card.tsx          new: §2.6
```
**Don't touch** anything else: not `page.tsx`, not `lib/`, not `components/team/*`, not `components/ui/*`, not `meeting-summary.tsx`, not `meeting-banner.tsx`. No new dependencies. If you believe a shared file needs a change, don't make it: describe it in your report.

## Implementation notes
- Facilitator = `meeting.facilitator.id === team.viewer.id`. Writer = `team.viewer.can_write`. Attending = `meeting.attendees.some(a => a.id === team.viewer.id)`. Time zone = `team.context.timezone`.
- Section order and titles come from `meeting.agenda` (never hard-code "IDS" text other than via the agenda; the next button label is `"Next: " + agenda[index + 1].title`).
- Timer: only `section-timer.tsx` calls `useSectionClock(meeting, receivedAt)` (it re-renders 4×/s; keep that component small). The banner-like announcements: keep the previous `tone` and `section` in refs; announce "<title> is over time" once when tone becomes `over`, and "Now in <title>" when the section changes.
- Section change (in `meeting-room.tsx`): `useEffect` on `meeting.section` that skips the first render, then `window.scrollTo({ top: 0, behavior })` (`"auto"` when `matchMedia("(prefers-reduced-motion: reduce)")` matches) and focuses the section `h2`.
- Advance: `mutate({ meetingId: meeting.id, fromSection: meeting.section })`. On error: if `error instanceof ApiError && error.status === 409` do nothing; else the toast from §6.
- Rating: selected value = `rate.isPending ? rate.variables?.rating : meeting.ratings.find(r => r.user.id === viewer.id)?.rating`.
- End: `useEndMeeting(team.id).mutate({ meetingId: meeting.id }, { onSuccess: close })`. The page switches to the summary by itself when the state turns "ended"; don't navigate.
- "This meeting" filters use `Date.parse` on ISO strings (`created_at`, `solved_at`, `started_at`); never compare date strings by slicing.
- Use `useChangeHighlight(containerRef, map)` for attendees (id → id), ratings (user id → rating) and the two "This meeting" lists (id → id). Memoize the maps.
- `h1` lives in the rail ("Level 10 Meeting"); the section title is the `h2`.

## Acceptance (run in `web/`, all must pass; paste the tail of each in your report)
```
npm ci
npm run typecheck
npm run lint
npm test
npm run build
```
Also: no `any`, no `console.log`, no hard-coded team/user/meeting ids, durations or dates (everything comes from the API), no colour-only status, every accessible name in design §7 exactly as written.

## Final report
Files changed; how the timer, the announcements and the section-change focus work; how 409s are handled; anything you couldn't do; "Deviations / choices".
