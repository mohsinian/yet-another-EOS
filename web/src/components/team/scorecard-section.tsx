"use client";

import { GaugeIcon } from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";
import { SectionCard } from "./section-card";

/** Stub: Phase 3 replaces this with the real Scorecard section. */
export function ScorecardSection({ teamId }: { teamId: string }) {
  return (
    <SectionCard id="scorecard" title="Scorecard" icon={GaugeIcon} meta={`Coming next (${teamId})`}>
      <div className="p-4">
        <Skeleton className="h-24 w-full" />
      </div>
    </SectionCard>
  );
}
