import type { components } from "@/lib/api/schema";

type Me = components["schemas"]["Me"];

export const LOGIN_PATH = "/login";

/** URL of a team's page. */
export function teamPath(teamId: string): string {
  return `/teams/${encodeURIComponent(teamId)}`;
}

/**
 * URL of the user's first team: where `/` and a successful sign-in land.
 * `/` when the user has no team, which the home page then explains.
 */
export function firstTeamPath(me: Me): string {
  const first = me.teams[0];
  return first ? teamPath(first.id) : "/";
}
