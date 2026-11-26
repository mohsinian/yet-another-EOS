"use client";

import { ChevronDownIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import type { components } from "@/lib/api/schema";
import { teamPath } from "@/lib/routes";

type TeamRef = components["schemas"]["TeamRef"];

type TeamSwitcherProps = {
  /** Every team the signed-in user can open. */
  teams: TeamRef[];
  currentTeamId: string;
};

export function TeamSwitcher({ teams, currentTeamId }: TeamSwitcherProps) {
  const router = useRouter();
  const current = teams.find((team) => team.id === currentTeamId);

  if (teams.length === 0) return null;

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        render={<Button variant="ghost" size="sm" className="max-w-56" />}
        aria-label="Switch team"
      >
        <span className="truncate">{current?.name ?? "Select a team"}</span>
        <ChevronDownIcon className="text-muted-foreground" aria-hidden="true" />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-56">
        {/* Base UI requires a menu label to sit inside its group (here the radio group). */}
        <DropdownMenuRadioGroup value={currentTeamId}>
          <DropdownMenuLabel>Teams</DropdownMenuLabel>
          {teams.map((team) => (
            <DropdownMenuRadioItem
              key={team.id}
              value={team.id}
              closeOnClick
              onClick={() => router.push(teamPath(team.id))}
            >
              {team.name}
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
