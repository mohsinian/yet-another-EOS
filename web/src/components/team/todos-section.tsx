"use client";

import { ListTodoIcon } from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";
import { SectionCard } from "./section-card";

/** Stub: Phase 3 replaces this with the real To-Dos section. */
export function TodosSection({ teamId }: { teamId: string }) {
  return (
    <SectionCard id="todos" title="To-Dos" icon={ListTodoIcon} meta={`Coming next (${teamId})`}>
      <div className="p-4">
        <Skeleton className="h-24 w-full" />
      </div>
    </SectionCard>
  );
}
