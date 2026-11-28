"use client";

import { EyeIcon, HistoryIcon } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { IssuesSection } from "@/components/team/issues-section";
import { MeetingBanner } from "@/components/team/meeting-banner";
import { RocksSection } from "@/components/team/rocks-section";
import { ScorecardSection } from "@/components/team/scorecard-section";
import { PageFrame, TeamLoadError } from "@/components/team/team-access";
import { TodosSection } from "@/components/team/todos-section";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { formatPlainDate, timeZoneLabel } from "@/lib/format";
import { useTeam } from "@/lib/queries/team";
import { activityPath } from "@/lib/routes";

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
        <div className="flex flex-wrap items-center gap-2">
          {viewer.role === "admin" && (
            <Link
              href={activityPath(teamId)}
              className={buttonVariants({ variant: "ghost", size: "sm" })}
            >
              <HistoryIcon aria-hidden="true" />
              Activity
            </Link>
          )}
          <MeetingBanner teamId={teamId} />
        </div>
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
