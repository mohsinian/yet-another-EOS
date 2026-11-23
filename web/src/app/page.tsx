"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { ErrorState } from "@/components/common/error-state";
import { LoadingState } from "@/components/common/loading-state";
import { isNetworkError } from "@/lib/api/errors";
import { useMe } from "@/lib/queries/auth";
import { firstTeamPath } from "@/lib/routes";

/** `/` has no content of its own: it sends the user to their first team. */
export default function HomePage() {
  const me = useMe();
  const router = useRouter();
  const destination = me.data && me.data.teams.length > 0 ? firstTeamPath(me.data) : null;

  useEffect(() => {
    if (destination) router.replace(destination);
  }, [destination, router]);

  if (me.isPending) {
    return <LoadingState className="flex-1" label="Loading your workspace…" />;
  }

  if (me.isError) {
    return (
      <ErrorState
        className="flex-1"
        title={isNetworkError(me.error) ? "Can't reach the API" : "Something went wrong"}
        message={me.error.message}
        onRetry={() => void me.refetch()}
        isRetrying={me.isFetching}
      />
    );
  }

  if (!destination) {
    return (
      <ErrorState
        className="flex-1"
        title="You're not on a team yet"
        message="Ask an admin to add you to a team, then reload this page."
      />
    );
  }

  // The redirect above is in flight.
  return <LoadingState className="flex-1" />;
}
