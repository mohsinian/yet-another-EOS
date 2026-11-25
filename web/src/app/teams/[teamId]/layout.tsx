"use client";

import { useParams } from "next/navigation";
import type { ReactNode } from "react";
import { AppHeader } from "@/components/shell/app-header";
import { useTeam } from "@/lib/queries/team";
import { useTeamEvents } from "@/lib/realtime/use-team-events";

/** App shell for every page of a team: the sticky header with the team switcher and user menu. */
export default function TeamLayout({ children }: { children: ReactNode }) {
  const { teamId } = useParams<{ teamId: string }>();
  // Gating on useTeam: a user without access never opens a stream that would be refused.
  const team = useTeam(teamId);
  const connection = useTeamEvents(teamId, { enabled: team.isSuccess });

  return (
    <div className="flex flex-1 flex-col">
      <AppHeader teamId={teamId} connection={connection} />
      {children}
    </div>
  );
}
