"use client";

import { TargetIcon } from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";
import { SectionCard } from "./section-card";

/** Stub: Phase 3 replaces this with the real Rocks section. */
export function RocksSection({ teamId }: { teamId: string }) {
  return (
    <SectionCard id="rocks" title="Rocks" icon={TargetIcon} meta={`Coming next (${teamId})`}>
      <div className="p-4">
        <Skeleton className="h-24 w-full" />
      </div>
    </SectionCard>
  );
}
