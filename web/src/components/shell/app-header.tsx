"use client";

import Link from "next/link";
import { ConnectionIndicator } from "@/components/shell/connection-indicator";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/errors";
import { useMe } from "@/lib/queries/auth";
import type { ConnectionStatus } from "@/lib/realtime/use-team-events";
import { TeamSwitcher } from "./team-switcher";
import { UserMenu } from "./user-menu";

type AppHeaderProps = {
  /** The team currently open, read from the URL. */
  teamId: string;
  /** Live status of the team's SSE stream; no indicator until the stream is mounted. */
  connection?: ConnectionStatus;
};

export function AppHeader({ teamId, connection }: AppHeaderProps) {
  const me = useMe();
  // A 401 is handled globally (a redirect to /login), so there is nothing to retry here.
  const retryable = me.isError && !(me.error instanceof ApiError && me.error.status === 401);

  return (
    <header className="sticky top-0 z-20 flex h-14 shrink-0 items-center gap-3 border-b bg-background px-4">
      <Link
        href="/"
        className="rounded-sm text-sm font-semibold tracking-tight outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        yet-another-EOS
      </Link>
      {/* self-center: with a fixed height, the default self-stretch pins it to the top */}
      <Separator orientation="vertical" className="h-4 data-vertical:self-center" />
      {me.isSuccess ? (
        <TeamSwitcher teams={me.data.teams} currentTeamId={teamId} />
      ) : (
        <Skeleton className="h-7 w-32 rounded-md" />
      )}
      <div className="ml-auto flex items-center gap-2">
        {connection && <ConnectionIndicator status={connection} />}
        {me.isPending && <Skeleton className="size-7 rounded-full" />}
        {me.data && <UserMenu user={me.data.user} />}
        {retryable && (
          <Button variant="outline" size="sm" onClick={() => void me.refetch()}>
            Retry
          </Button>
        )}
      </div>
    </header>
  );
}
