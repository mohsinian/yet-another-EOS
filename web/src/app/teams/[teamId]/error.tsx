"use client";

import { CrashState } from "@/components/common/crash-state";

/** A crash in a team page (Team page, meeting, summary). The header above it keeps working. */
export default function TeamPageError({ error, retry }: { error: unknown; retry: () => void }) {
  return <CrashState error={error} retry={retry} />;
}
