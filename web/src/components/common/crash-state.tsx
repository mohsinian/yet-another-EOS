"use client";

import { useEffect } from "react";
import { ErrorState } from "@/components/common/error-state";
import { Button } from "@/components/ui/button";

/**
 * What an error boundary (`error.tsx`) shows when a component crashed while rendering.
 * "Try again" re-renders the crashed part; "Reload page" starts over from the server.
 * The error is logged to the console so a bug report can include it.
 */
export function CrashState({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  const message = error instanceof Error && error.message ? error.message : undefined;

  return (
    <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-10 sm:px-6">
      <ErrorState
        title="Something went wrong on this page"
        message={message ?? "An unexpected error stopped this page from rendering."}
        action={
          <div className="flex gap-2">
            <Button size="sm" onClick={retry}>
              Try again
            </Button>
            <Button size="sm" variant="outline" onClick={() => window.location.reload()}>
              Reload page
            </Button>
          </div>
        }
      />
    </main>
  );
}
