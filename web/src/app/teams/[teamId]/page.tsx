"use client";

import {
  GaugeIcon,
  ListTodoIcon,
  MessageSquareWarningIcon,
  TargetIcon,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import type { ReactNode } from "react";
import { ErrorState } from "@/components/common/error-state";
import { LoadingState } from "@/components/common/loading-state";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError, isNetworkError } from "@/lib/api/errors";
import { useMe } from "@/lib/queries/auth";
import { firstTeamPath } from "@/lib/routes";

/** Placeholder sections; Phase 3 replaces them with the real ones. */
const SECTIONS: ReadonlyArray<{ title: string; icon: LucideIcon }> = [
  { title: "Scorecard", icon: GaugeIcon },
  { title: "Issues", icon: MessageSquareWarningIcon },
  { title: "To-Dos", icon: ListTodoIcon },
  { title: "Rocks", icon: TargetIcon },
];

export default function TeamPage() {
  const { teamId } = useParams<{ teamId: string }>();
  const me = useMe();

  if (me.isPending) return <TeamPageSkeleton />;

  if (me.isError) {
    return (
      <PageFrame>
        {me.error instanceof ApiError && me.error.status === 401 ? (
          // The redirect to /login is already on its way (see app/providers.tsx).
          <LoadingState label="Redirecting to sign in…" />
        ) : (
          <ErrorState
            title={isNetworkError(me.error) ? "Can't reach the API" : "Something went wrong"}
            message={me.error.message}
            onRetry={() => void me.refetch()}
            isRetrying={me.isFetching}
          />
        )}
      </PageFrame>
    );
  }

  const team = me.data.teams.find((candidate) => candidate.id === teamId);

  if (!team) {
    const firstTeam = me.data.teams[0];
    return (
      <PageFrame>
        <ErrorState
          title="You don't have access to this team"
          message="The server enforces this too. Ask an admin to add you, or go back to a team you belong to."
          action={
            <Link
              href={firstTeamPath(me.data)}
              className={buttonVariants({ variant: "outline", size: "sm" })}
            >
              {firstTeam ? `Back to ${firstTeam.name}` : "Back to home"}
            </Link>
          }
        />
      </PageFrame>
    );
  }

  return (
    <PageFrame>
      <h1 className="text-xl font-semibold tracking-tight">{team.name}</h1>
      <div className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {SECTIONS.map(({ title, icon: Icon }) => (
          <Card key={title}>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Icon className="size-4 text-muted-foreground" aria-hidden="true" />
                {title}
              </CardTitle>
              <CardDescription>Coming next</CardDescription>
            </CardHeader>
            <CardContent>
              <Skeleton className="h-20 w-full" />
            </CardContent>
          </Card>
        ))}
      </div>
    </PageFrame>
  );
}

function PageFrame({ children }: { children: ReactNode }) {
  return <main className="mx-auto w-full max-w-6xl flex-1 px-6 py-6">{children}</main>;
}

/** Same shape as the loaded page, so nothing jumps when the user arrives. */
function TeamPageSkeleton() {
  return (
    <PageFrame>
      <div role="status" aria-label="Loading team" className="space-y-5">
        <Skeleton className="h-6 w-40" />
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {SECTIONS.map(({ title }) => (
            <Skeleton key={title} className="h-32 rounded-xl" />
          ))}
        </div>
      </div>
    </PageFrame>
  );
}
