"use client";

import { useParams } from "next/navigation";
import type { ReactNode } from "react";
import { AppHeader } from "@/components/shell/app-header";

/** App shell for every page of a team: the sticky header with the team switcher and user menu. */
export default function TeamLayout({ children }: { children: ReactNode }) {
  const { teamId } = useParams<{ teamId: string }>();

  return (
    <div className="flex flex-1 flex-col">
      <AppHeader teamId={teamId} />
      {children}
    </div>
  );
}
