"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useMemo } from "react";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { PageFrame, TeamLoadError } from "@/components/team/team-access";
import { Button, buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { errorMessage } from "@/lib/api/errors";
import { formatPlainDate, timeZoneLabel } from "@/lib/format";
import { useActivity } from "@/lib/queries/audit";
import { useTeam } from "@/lib/queries/team";
import { teamPath } from "@/lib/routes";

/**
 * The Activity page: the team's audit trail, newest first (spec 7b). The server
 * decides who may read it (`GET …/audit` is admins only); a non-admin who opens
 * the URL sees an explanation instead of an error.
 *
 * Times and day headings are shown in the team's company time, like everywhere
 * else in the app. Days are grouped by the calendar date an instant falls on in
 * that zone, so an event at 11pm CST stays under its own day.
 */

// One formatter per zone (building an Intl.DateTimeFormat is the slow part), the
// same caching pattern lib/format.ts uses — plus the U+202F some ICU versions put
// before AM/PM, normalised to a plain space.
const clockFormatterCache = new Map<string, Intl.DateTimeFormat>();

function formatClockTime(iso: string, timeZone: string): string {
  let formatter = clockFormatterCache.get(timeZone);
  if (!formatter) {
    formatter = new Intl.DateTimeFormat("en-US", { timeZone, hour: "numeric", minute: "2-digit" });
    clockFormatterCache.set(timeZone, formatter);
  }
  return formatter.format(new Date(iso)).replaceAll(" ", " ");
}

/** The calendar date of an instant in `timeZone`, as "YYYY-MM-DD" (a group key).
 * Never slice the ISO string for this: its UTC date can be a day later. */
function plainDateInZone(iso: string, timeZone: string): string {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date(iso));
  const get = (type: string) => parts.find((part) => part.type === type)?.value ?? "";
  return `${get("year")}-${get("month")}-${get("day")}`;
}

export default function ActivityPage() {
  const { teamId } = useParams<{ teamId: string }>();
  const team = useTeam(teamId);

  if (team.isPending)
    return (
      <PageFrame>
        <ActivitySkeleton />
      </PageFrame>
    );

  if (team.isError) {
    return (
      <PageFrame>
        <TeamLoadError
          error={team.error}
          onRetry={() => void team.refetch()}
          isRetrying={team.isFetching}
        />
      </PageFrame>
    );
  }

  if (team.data.viewer.role !== "admin") {
    return (
      <PageFrame>
        <EmptyState
          title="Only admins can see the activity log."
          action={
            <Link
              href={teamPath(teamId)}
              className={buttonVariants({ variant: "outline", size: "sm" })}
            >
              Back to {team.data.name}
            </Link>
          }
        />
      </PageFrame>
    );
  }

  return (
    <ActivityList
      teamId={teamId}
      teamName={team.data.name}
      timezone={team.data.context.timezone}
      today={team.data.context.today}
    />
  );
}

function ActivityList({
  teamId,
  teamName,
  timezone,
  today,
}: {
  teamId: string;
  teamName: string;
  timezone: string;
  /** The company's date today, so day headings name the year only when it isn't this one. */
  today: string;
}) {
  const activity = useActivity(teamId);

  // Events come newest first across pages; grouped into days, still newest first.
  const days = useMemo(() => {
    const events = activity.data?.pages.flatMap((page) => page.events) ?? [];
    const grouped = new Map<string, typeof events>();
    for (const event of events) {
      const day = plainDateInZone(event.at, timezone);
      const list = grouped.get(day);
      if (list) list.push(event);
      else grouped.set(day, [event]);
    }
    return [...grouped];
  }, [activity.data, timezone]);

  return (
    <PageFrame>
      <div className="space-y-4">
        <div>
          <Link
            href={teamPath(teamId)}
            className={buttonVariants({ variant: "ghost", size: "sm", className: "-ml-2 text-muted-foreground" })}
          >
            ← {teamName}
          </Link>
          <h1 className="mt-1 text-xl font-semibold tracking-tight">Activity</h1>
          <p className="mt-0.5 text-sm text-muted-foreground">
            Every change in this team, newest first · Times in {timeZoneLabel(timezone)}
          </p>
        </div>

        <div className="rounded-xl bg-card ring-1 ring-foreground/10">
          {activity.isPending ? (
            <ActivitySkeleton />
          ) : activity.isError ? (
            <ErrorState
              title="Couldn't load the activity log"
              message={errorMessage(activity.error)}
              onRetry={() => void activity.refetch()}
              isRetrying={activity.isFetching}
            />
          ) : days.length === 0 ? (
            <EmptyState
              title="No activity yet."
              message="Changes people make in this team show up here."
            />
          ) : (
            <>
              {days.map(([day, events]) => (
                <section key={day} className="not-last:border-b">
                  <h2 className="px-4 pt-4 pb-1 text-xs font-medium text-muted-foreground">
                    {formatPlainDate(day, { weekday: true, year: day.slice(0, 4) !== today.slice(0, 4) })}
                  </h2>
                  <ul className="divide-y">
                    {events.map((event) => (
                      <li key={event.id} className="flex items-start gap-3 px-4 py-2.5 text-sm">
                        <span className="w-16 shrink-0 text-xs text-muted-foreground tabular-nums">
                          {formatClockTime(event.at, timezone)}
                        </span>
                        <p className="min-w-0">
                          <span className="font-medium">{event.actor.name}</span>{" "}
                          <span>{event.summary}</span>
                        </p>
                      </li>
                    ))}
                  </ul>
                </section>
              ))}
              {activity.hasNextPage && (
                <footer className="border-t px-4 py-3">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => void activity.fetchNextPage()}
                    disabled={activity.isFetchingNextPage}
                  >
                    Load older
                  </Button>
                </footer>
              )}
            </>
          )}
        </div>
      </div>
    </PageFrame>
  );
}

/** Same shape as the loaded list, so nothing jumps when the data arrives. */
function ActivitySkeleton() {
  return (
    <div role="status" aria-label="Loading activity">
      <ul className="divide-y">
        {Array.from({ length: 8 }, (_, index) => (
          <li key={index} className="flex items-start gap-3 px-4 py-2.5">
            <Skeleton className="mt-0.5 h-4 w-14" />
            <Skeleton className="mt-0.5 h-4 flex-1" />
          </li>
        ))}
      </ul>
    </div>
  );
}
