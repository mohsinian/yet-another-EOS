"use client";

import { EyeIcon } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import type { ReactNode } from "react";
import { ErrorState } from "@/components/common/error-state";
import { LoadingState } from "@/components/common/loading-state";
import { IssuesSection } from "@/components/team/issues-section";
import { RocksSection } from "@/components/team/rocks-section";
import { ScorecardSection } from "@/components/team/scorecard-section";
import { TodosSection } from "@/components/team/todos-section";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError, isNetworkError } from "@/lib/api/errors";
import { formatPlainDate } from "@/lib/format";
import { useMe } from "@/lib/queries/auth";
import { useTeam } from "@/lib/queries/team";
import { firstTeamPath } from "@/lib/routes";

/**
 * The Team page: Scorecard, Issues, To-Dos and Rocks for one team.
 *
 * Each section loads (and fails) on its own; this page only checks that the team exists
 * and the user may open it. The server decides that: a 403 or 404 from GET /api/teams/{id}
 * is shown as "no access", whatever id was typed into the URL.
 */
export default function TeamPage() {
  const { teamId } = useParams<{ teamId: string }>();
  const team = useTeam(teamId);

  if (team.isPending) return <TeamPageSkeleton />;

  if (team.isError) {
    const status = team.error instanceof ApiError ? team.error.status : undefined;
    if (status === 401) {
      // The redirect to /login is already on its way (see app/providers.tsx).
      return (
        <PageFrame>
          <LoadingState label="Redirecting to sign in…" />
        </PageFrame>
      );
    }
    if (status === 403 || status === 404) return <NoAccess />;
    return (
      <PageFrame>
        <ErrorState
          title={isNetworkError(team.error) ? "Can't reach the API" : "Couldn't load this team"}
          message={team.error.message}
          onRetry={() => void team.refetch()}
          isRetrying={team.isFetching}
        />
      </PageFrame>
    );
  }

  const { name, company, context, viewer } = team.data;

  return (
    <PageFrame>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-xl font-semibold tracking-tight">{name}</h1>
          <p className="mt-0.5 text-sm text-muted-foreground">
            {company.name} · {formatPlainDate(context.today, { weekday: true })} · Times in{" "}
            {timeZoneLabel(context.timezone)}
          </p>
        </div>
        {/* Phase 4: "Start meeting" / "Meeting in progress → Join" goes here. */}
      </div>

      {!viewer.can_write && (
        <Alert className="mt-4">
          <EyeIcon aria-hidden="true" />
          <AlertDescription>
            You&apos;re viewing as an Observer. You can see everything but can&apos;t make changes.
          </AlertDescription>
        </Alert>
      )}

      <div className="mt-5 grid gap-5 lg:grid-cols-12">
        <div className="min-w-0 lg:col-span-12">
          <ScorecardSection teamId={teamId} />
        </div>
        <div className="min-w-0 lg:col-span-7">
          <IssuesSection teamId={teamId} />
        </div>
        <div className="min-w-0 lg:col-span-5">
          <TodosSection teamId={teamId} />
        </div>
        <div className="min-w-0 lg:col-span-12">
          <RocksSection teamId={teamId} />
        </div>
      </div>
    </PageFrame>
  );
}

/** "America/Chicago" -> "Central Time" (the generic name, right in winter and summer). */
function timeZoneLabel(timeZone: string): string {
  const part = new Intl.DateTimeFormat("en-US", { timeZone, timeZoneName: "longGeneric" })
    .formatToParts(new Date())
    .find((p) => p.type === "timeZoneName");
  return part?.value ?? timeZone;
}

function NoAccess() {
  const me = useMe();
  const firstTeam = me.data?.teams[0];

  return (
    <PageFrame>
      <ErrorState
        title="You don't have access to this team"
        message="The server enforces this too. Ask an admin to add you, or go back to a team you belong to."
        action={
          me.data && (
            <Link
              href={firstTeamPath(me.data)}
              className={buttonVariants({ variant: "outline", size: "sm" })}
            >
              {firstTeam ? `Back to ${firstTeam.name}` : "Back to home"}
            </Link>
          )
        }
      />
    </PageFrame>
  );
}

function PageFrame({ children }: { children: ReactNode }) {
  return <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6">{children}</main>;
}

/** Same shape as the loaded page, so nothing jumps when the data arrives. */
function TeamPageSkeleton() {
  return (
    <PageFrame>
      <div role="status" aria-label="Loading team" className="space-y-5">
        <div className="space-y-2">
          <Skeleton className="h-6 w-40" />
          <Skeleton className="h-4 w-72" />
        </div>
        <Skeleton className="h-72 rounded-xl" />
        <div className="grid gap-5 lg:grid-cols-12">
          <Skeleton className="h-80 rounded-xl lg:col-span-7" />
          <Skeleton className="h-80 rounded-xl lg:col-span-5" />
        </div>
      </div>
    </PageFrame>
  );
}
