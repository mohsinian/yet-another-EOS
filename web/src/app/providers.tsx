"use client";

import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { ApiError } from "@/lib/api/errors";
import { LOGIN_PATH } from "@/lib/routes";

/** Retrying cannot fix these, so queries fail immediately instead of pausing on them. */
const NO_RETRY_STATUSES = new Set([401, 403, 404, 422]);

/** At most two retries (for network blips and 5xx), none for the statuses above. */
function retry(failureCount: number, error: unknown): boolean {
  if (error instanceof ApiError && NO_RETRY_STATUSES.has(error.status)) {
    return false;
  }
  return failureCount < 2;
}

/**
 * A 401 means the session is gone. A full page load to /login drops every
 * cached query and every piece of UI state that belonged to that user.
 */
function redirectToLoginOn401(error: unknown) {
  if (typeof window === "undefined") return;
  if (!(error instanceof ApiError) || error.status !== 401) return;
  if (window.location.pathname === LOGIN_PATH) return;
  window.location.assign(LOGIN_PATH);
}

function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 10_000,
        refetchOnWindowFocus: true,
        retry,
      },
    },
    queryCache: new QueryCache({ onError: redirectToLoginOn401 }),
    mutationCache: new MutationCache({ onError: redirectToLoginOn401 }),
  });
}

export function Providers({ children }: { children: ReactNode }) {
  // useState gives each browser session one client (and every server render its own).
  const [queryClient] = useState(createQueryClient);

  return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
}
