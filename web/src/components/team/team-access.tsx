"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { ErrorState } from "@/components/common/error-state";
import { LoadingState } from "@/components/common/loading-state";
import { buttonVariants } from "@/components/ui/button";
import { ApiError, isNetworkError } from "@/lib/api/errors";
import { useMe } from "@/lib/queries/auth";
import { firstTeamPath } from "@/lib/routes";
import { cn } from "cn";

/** The page body under the app header: centred, padded, max 1280 px (or wider for the meeting). */
export function PageFrame({ children, wide = false }: { children: ReactNode; wide?: boolean }) {
  return (
    <main className={cn("mx-auto w-full flex-1 px-4 py-6 sm:px-6", wide ? "max-w-[96rem]" : "max-w-7xl")}>
      {children}
    </main>
  );
}

/**
 * What a team page shows when `GET /api/teams/{id}` failed. The server decides access:
 * a 403 or 404 is "no access", whatever id was typed into the URL.
 */
export function TeamLoadError({
  error,
  onRetry,
  isRetrying,
}: {
  error: Error;
  onRetry: () => void;
  isRetrying: boolean;
}) {
  const status = error instanceof ApiError ? error.status : undefined;
  if (status === 401) {
    // The redirect to /login is already on its way (see app/providers.tsx).
    return <LoadingState label="Redirecting to sign in…" />;
  }
  if (status === 403 || status === 404) return <NoAccess />;
  return (
    <ErrorState
      title={isNetworkError(error) ? "Can't reach the API" : "Couldn't load this team"}
      message={error.message}
      onRetry={onRetry}
      isRetrying={isRetrying}
    />
  );
}

function NoAccess() {
  const me = useMe();
  const firstTeam = me.data?.teams[0];

  return (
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
  );
}
