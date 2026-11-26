"use client";

import { CrashState } from "@/components/common/crash-state";

/** A crash anywhere under the root layout, including a team's header (`teams/[teamId]/layout.tsx`). */
export default function AppError({ error, retry }: { error: unknown; retry: () => void }) {
  return <CrashState error={error} retry={retry} />;
}
