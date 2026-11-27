# Spec 4c: the meeting summary and the Team page meeting banner

> **You are the implementation worker, not the orchestrator.** Ignore the orchestrator/delegation rules in `CLAUDE.md`: never run `glm-worker` or `glm-fleet`, implement everything yourself. Do not commit, push or switch branches. Never run `docker compose down`, `docker rm`, `docker volume rm` or anything that stops or removes containers or volumes.

You cannot ask questions. Where this spec is silent, follow `specs/phase-4-ui-design.md`, then `specs/phase-3-ui-design.md`; where all are silent, pick the simplest conventional option and list it under "Deviations / choices" in your final report. **Don't redesign**: the design is decided.

## Goal
Build (1) the Team page's meeting banner, "Start meeting" or "Meeting in progress · Join meeting" (`specs/phase-4-ui-design.md` §1), and (2) the frozen meeting summary (§4), with the states, toasts and accessible names in §5–§7. Another worker builds the live meeting room at the same time in other files.

## Read first (in this order)
1. `specs/phase-4-ui-design.md` (the design) and `specs/phase-3-ui-design.md` §10 (building blocks).
2. `.claude/skills/emil-design-eng/SKILL.md` and `.claude/skills/ask-sonner/SKILL.md`.
3. `web/AGENTS.md`: Next.js 16; check `web/node_modules/next/dist/docs/` before using a Next API you're unsure of (`useRouter` comes from `next/navigation`).
4. Existing code to use, not rewrite:
   - `web/src/app/teams/[teamId]/page.tsx` already renders `<MeetingBanner teamId={teamId} />` in the title row; `web/src/app/teams/[teamId]/meetings/[meetingId]/page.tsx` renders `<MeetingSummaryView team={…} meetingId={…} />` (read both; don't edit them).
   - The stubs you replace: `web/src/components/team/meeting-banner.tsx` (keep `export function MeetingBanner({ teamId }: { teamId: string })`) and `web/src/components/meeting/meeting-summary.tsx` (keep `MeetingSummaryView` and `MeetingSummaryViewProps` exactly).
   - `web/src/lib/queries/meetings.ts` (`useActiveMeeting`, `useStartMeeting`, `useMeetingSummary`, `runningMeetingId`), `web/src/lib/queries/team.ts` (`useTeam`), `web/src/lib/meeting-clock.ts` (`useSectionClock`, `formatClock`), `web/src/lib/routes.ts` (`meetingPath`, `teamPath`), `web/src/lib/format.ts` (`formatTime`, `formatPlainDate`, `formatWeek`, `formatScore`, `roleLabel`, `initials`), `web/src/lib/api/errors.ts` (`ApiError`, `errorMessage`), `web/src/components/team/status.tsx` (`MeasurableStatusIcon`), `SectionCard`, `components/common/*`.
   - `web/src/components/ui/*`: shadcn on **Base UI** (compose with the `render` prop, no `asChild`). A `Link` styled as a button: `className={buttonVariants({ size: "sm" })}`.

## Setup
The worktree has no `node_modules`. Run `npm ci` in `web/` first.

## Scope (create or edit only these)
```
web/src/components/team/meeting-banner.tsx        replace the stub
web/src/components/meeting/meeting-summary.tsx    replace the stub (you may split parts into new files under web/src/components/meeting/summary/)
```
**Don't touch** anything else: not the pages, not `lib/`, not `components/ui/*`, not the other `components/meeting/*` files (another worker owns them). No new dependencies. If a shared file needs a change, describe it in your report instead.

## Implementation notes
- Banner: `useTeam(teamId)` for `viewer` (writer? already attending?) and `context.timezone`; `useActiveMeeting(teamId)` for the meeting, and its `dataUpdatedAt` as `receivedAt` for `useSectionClock`. Section title = the agenda item whose `key === meeting.section`. Put the ticking timer in a tiny child component so only it re-renders 4×/s.
- Start: `useStartMeeting(teamId).mutate(undefined, { onSuccess: (m) => router.push(meetingPath(teamId, m.id)), onError: … })` as in design §1.
- Summary: `useMeetingSummary(team.id, meetingId)`. The 409 case (§4): `error instanceof ApiError && error.status === 409` → "Saving the summary…" and `setTimeout(() => refetch(), 1000)` once (clean up the timer on unmount).
- The summary's date: the company-time calendar date of `started_at` (see design §4). Never slice ISO strings.
- Status text in the summary table: "On track" / "Off track" / "Pending", next to `MeasurableStatusIcon` with `decorative` (the text names it).
- Rating display: `rating.toFixed(1)` (the server already rounded half up). Never compute an average on the client.

## Acceptance (run in `web/`, all must pass; paste the tail of each in your report)
```
npm ci
npm run typecheck
npm run lint
npm test
npm run build
```
Also: no `any`, no `console.log`, no hard-coded team/user/meeting ids or dates, no colour-only status, the accessible names in design §7 exactly as written.

## Final report
Files changed; how start/409 and the summary's 409 are handled; anything you couldn't do; "Deviations / choices".
