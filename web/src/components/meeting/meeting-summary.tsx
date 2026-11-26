"use client";

import {
  ArrowLeftIcon,
  GaugeIcon,
  ListTodoIcon,
  MessageSquareWarningIcon,
  UsersIcon,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useRef } from "react";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { LoadingState } from "@/components/common/loading-state";
import { SectionCard } from "@/components/team/section-card";
import { MeasurableStatusIcon } from "@/components/team/status";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ApiError, errorMessage } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import {
  formatPlainDate,
  formatScore,
  formatTime,
  formatWeek,
  initials,
  roleLabel,
} from "@/lib/format";
import { useMeetingSummary } from "@/lib/queries/meetings";
import { teamPath } from "@/lib/routes";

type TeamDetail = components["schemas"]["TeamDetail"];
type MeetingSummaryData = components["schemas"]["MeetingSummary"];
type SummaryAttendee = MeetingSummaryData["attendees"][number];
type SummaryIssue = MeetingSummaryData["issues_solved"][number];
type SummaryMeasurable = MeetingSummaryData["measurables"][number];
type SummaryRating = MeetingSummaryData["ratings"][number];
type SummaryTodo = MeetingSummaryData["todos_created"][number];
type SummaryStatus = SummaryMeasurable["status"];

/** Printed form of a measurable status: "On track", "Off track", "Pending". */
const SUMMARY_STATUS_TEXT: Record<SummaryStatus, string> = {
  on_track: "On track",
  off_track: "Off track",
  pending: "Pending",
};

// One formatter per zone: the summary's date is the calendar date of `started_at`
// in company time (a 6 AM UTC start is still "Tuesday" in Chicago). Never slice
// the ISO string for this: its UTC date can be a day earlier or later.
const companyDateFormatters = new Map<string, Intl.DateTimeFormat>();

function formatCompanyDate(iso: string, timeZone: string): string {
  let formatter = companyDateFormatters.get(timeZone);
  if (!formatter) {
    formatter = new Intl.DateTimeFormat("en-US", {
      timeZone,
      weekday: "long",
      month: "short",
      day: "numeric",
    });
    companyDateFormatters.set(timeZone, formatter);
  }
  return formatter.format(new Date(iso));
}

/** "9:00 – 10:15 AM CST": the zone once when both ends share it (not across a DST switch). */
function formatTimeRange(startIso: string, endIso: string, timeZone: string): string {
  const start = formatTime(startIso, timeZone);
  const end = formatTime(endIso, timeZone);
  const startParts = start.split(" ");
  const endParts = end.split(" ");
  // ["9:00", "AM", "CST"]: drop the start's AM/PM and zone when both match the end's.
  if (startParts[1] === endParts[1] && startParts[2] === endParts[2]) {
    return `${startParts[0]} – ${end}`;
  }
  return `${start} – ${end}`;
}

export type MeetingSummaryViewProps = {
  team: TeamDetail;
  meetingId: string;
};

/**
 * The frozen summary of an ended meeting. Renders only what
 * `useMeetingSummary` returns: later edits to the team's data don't leak in.
 */
export function MeetingSummaryView({ team, meetingId }: MeetingSummaryViewProps) {
  const summary = useMeetingSummary(team.id, meetingId);
  const { error, refetch } = summary;

  // The endpoint 409s while the server is still freezing the summary — only
  // possible in the seconds right after the meeting ended. It arrives a moment
  // later: show "Saving…" and refetch once after a second (timer cleaned up on
  // unmount; a second 409 doesn't reschedule).
  const scheduledRefetch = useRef(false);
  useEffect(() => {
    if (!(error instanceof ApiError) || error.status !== 409) return;
    if (scheduledRefetch.current) return;
    scheduledRefetch.current = true;
    const timer = setTimeout(() => void refetch(), 1000);
    return () => {
      clearTimeout(timer);
      // Unmounted before it fired (or React's dev double-run): allow scheduling again.
      scheduledRefetch.current = false;
    };
  }, [error, refetch]);

  if (summary.isPending) return <SummarySkeleton />;

  if (summary.isError) {
    return error instanceof ApiError && error.status === 409 ? (
      <LoadingState label="Saving the summary…" />
    ) : (
      <ErrorState
        title="Couldn't load the summary"
        message={errorMessage(error)}
        onRetry={() => void summary.refetch()}
        isRetrying={summary.isFetching}
      />
    );
  }

  const data = summary.data;
  const timezone = team.context.timezone;

  return (
    <div className="space-y-5">
      <Link
        href={teamPath(team.id)}
        className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeftIcon className="size-4" aria-hidden="true" />
        {team.name}
      </Link>

      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-xl font-semibold tracking-tight">Meeting summary</h1>
          <p className="mt-0.5 text-sm text-muted-foreground">
            {formatCompanyDate(data.started_at, timezone)} ·{" "}
            {formatTimeRange(data.started_at, data.ended_at, timezone)} · Facilitated by{" "}
            {data.facilitator.name}
          </p>
          <p className="mt-1 text-sm text-muted-foreground">
            Saved when the meeting ended; later edits don&apos;t change it.
          </p>
        </div>
        <div className="rounded-xl border px-5 py-3 text-center">
          {data.rating === null ? (
            <>
              <div className="text-3xl font-semibold tabular-nums">—</div>
              <div className="text-xs text-muted-foreground">No ratings</div>
            </>
          ) : (
            <>
              <div className="text-3xl font-semibold tabular-nums">{data.rating.toFixed(1)}</div>
              <div className="text-xs text-muted-foreground">average</div>
              <div className="text-xs text-muted-foreground">{data.ratings.length} rated</div>
            </>
          )}
        </div>
      </div>

      <SummaryScorecard week={data.scorecard_week} measurables={data.measurables} />

      <div className="grid gap-5 lg:grid-cols-2">
        <IssuesSolvedCard issues={data.issues_solved} timezone={timezone} />
        <TodosCreatedCard todos={data.todos_created} />
      </div>

      <AttendeesCard
        attendees={data.attendees}
        ratings={data.ratings}
        facilitatorId={data.facilitator.id}
      />
    </div>
  );
}

/** The Scorecard as it stood when the meeting ended: name, owner, score, status. */
function SummaryScorecard({
  week,
  measurables,
}: {
  week: string;
  measurables: SummaryMeasurable[];
}) {
  return (
    <SectionCard
      id="summary-scorecard"
      title={`Scorecard · week of ${formatWeek(week)}`}
      icon={GaugeIcon}
    >
      {measurables.length === 0 ? (
        <EmptyState title="No Measurables yet" />
      ) : (
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead className="px-4 py-2.5">Measurable</TableHead>
              <TableHead className="px-4 py-2.5">Owner</TableHead>
              <TableHead className="px-4 py-2.5 text-right">Score</TableHead>
              <TableHead className="px-4 py-2.5">Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {measurables.map((measurable) => (
              <TableRow key={measurable.id} className="hover:bg-transparent">
                <TableCell className="px-4 py-2.5">
                  <span className="font-medium">{measurable.name}</span>{" "}
                  <span className="text-muted-foreground">({measurable.unit})</span>
                </TableCell>
                <TableCell className="px-4 py-2.5">{measurable.owner.name}</TableCell>
                <TableCell className="px-4 py-2.5 text-right tabular-nums">
                  {measurable.value === null ? "—" : formatScore(measurable.value)}
                </TableCell>
                <TableCell className="px-4 py-2.5">
                  {/* The text names the status; the icon is decorative. */}
                  <span className="flex items-center gap-1.5">
                    <MeasurableStatusIcon status={measurable.status} decorative />
                    <span>
                      {SUMMARY_STATUS_TEXT[measurable.status]}
                      {measurable.status === "off_track" && measurable.value === null
                        ? " (no score)"
                        : ""}
                    </span>
                  </span>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </SectionCard>
  );
}

/** The Issues solved in this meeting, with their resolution notes. */
function IssuesSolvedCard({ issues, timezone }: { issues: SummaryIssue[]; timezone: string }) {
  return (
    <SectionCard
      id="summary-issues"
      title={`Issues solved · ${issues.length}`}
      icon={MessageSquareWarningIcon}
    >
      {issues.length === 0 ? (
        <p className="px-4 py-3 text-sm text-muted-foreground">
          No Issues were solved in this meeting.
        </p>
      ) : (
        <ul className="divide-y">
          {issues.map((issue) => (
            <li key={issue.id} className="px-4 py-2.5">
              <p className="text-sm">{issue.title}</p>
              {issue.resolution_note && (
                <p className="mt-1 text-sm whitespace-pre-wrap">“{issue.resolution_note}”</p>
              )}
              <p className="mt-1 text-xs text-muted-foreground">
                Solved {formatTime(issue.solved_at, timezone)}
              </p>
            </li>
          ))}
        </ul>
      )}
    </SectionCard>
  );
}

/** The To-Dos created in this meeting: title, owner, due date. */
function TodosCreatedCard({ todos }: { todos: SummaryTodo[] }) {
  return (
    <SectionCard id="summary-todos" title={`To-Dos created · ${todos.length}`} icon={ListTodoIcon}>
      {todos.length === 0 ? (
        <p className="px-4 py-3 text-sm text-muted-foreground">
          No To-Dos were created in this meeting.
        </p>
      ) : (
        <ul className="divide-y">
          {todos.map((todo) => (
            <li key={todo.id} className="px-4 py-2.5">
              <p className="text-sm">{todo.title}</p>
              <p className="mt-1 text-xs text-muted-foreground">
                {todo.owner.name} · Due {formatPlainDate(todo.due_date, { weekday: true })}
              </p>
            </li>
          ))}
        </ul>
      )}
    </SectionCard>
  );
}

/** Everyone who was in the meeting, and their rating (observers don't rate). */
function AttendeesCard({
  attendees,
  ratings,
  facilitatorId,
}: {
  attendees: SummaryAttendee[];
  ratings: SummaryRating[];
  facilitatorId: string;
}) {
  return (
    <SectionCard
      id="summary-attendees"
      title={`Attendees and ratings · ${attendees.length}`}
      icon={UsersIcon}
    >
      <ul className="divide-y">
        {attendees.map((attendee) => (
          <li key={attendee.id} className="flex items-center gap-2.5 px-4 py-2.5">
            <Avatar size="sm">
              <AvatarFallback>{initials(attendee.name)}</AvatarFallback>
            </Avatar>
            <span className="min-w-0 truncate text-sm">{attendee.name}</span>
            {attendee.id === facilitatorId && <Badge>Facilitator</Badge>}
            <Badge variant={attendee.role === "observer" ? "outline" : "secondary"}>
              {roleLabel(attendee.role)}
            </Badge>
            <span className="ml-auto shrink-0">
              <AttendeeRating attendee={attendee} ratings={ratings} />
            </span>
          </li>
        ))}
      </ul>
    </SectionCard>
  );
}

/** The rating this attendee gave, "Didn't rate", or "—" for observers. */
function AttendeeRating({
  attendee,
  ratings,
}: {
  attendee: SummaryAttendee;
  ratings: SummaryRating[];
}) {
  if (attendee.role === "observer") {
    return (
      <span className="text-sm text-muted-foreground">
        —<span className="sr-only"> (observers don&apos;t rate)</span>
      </span>
    );
  }
  const rating = ratings.find((entry) => entry.user_id === attendee.id);
  if (!rating) {
    return <span className="text-xs text-muted-foreground">Didn&apos;t rate</span>;
  }
  return <span className="text-sm font-semibold tabular-nums">{rating.rating}</span>;
}

/** Same shape as the loaded summary (header + the three card groups), so nothing jumps. */
function SummarySkeleton() {
  return (
    <div role="status" aria-label="Loading summary" className="space-y-5">
      <Skeleton className="h-4 w-20" />
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-2">
          <Skeleton className="h-6 w-44" />
          <Skeleton className="h-4 w-80" />
          <Skeleton className="h-4 w-64" />
        </div>
        <Skeleton className="h-24 w-32 rounded-xl" />
      </div>
      <Skeleton className="h-44 rounded-xl" />
      <div className="grid gap-5 lg:grid-cols-2">
        <Skeleton className="h-36 rounded-xl" />
        <Skeleton className="h-36 rounded-xl" />
      </div>
      <Skeleton className="h-36 rounded-xl" />
    </div>
  );
}
