"use client";

import { MessageSquareWarningIcon } from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";
import { SectionCard } from "./section-card";

/** Stub: Phase 3 replaces this with the real Issues section. */
export function IssuesSection({ teamId }: { teamId: string }) {
  return (
    <SectionCard id="issues" title="Issues" icon={MessageSquareWarningIcon} meta={`Coming next (${teamId})`}>
      <div className="p-4">
        <Skeleton className="h-24 w-full" />
      </div>
    </SectionCard>
  );
}
