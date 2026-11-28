import type { components } from "@/lib/api/schema";

type Me = components["schemas"]["Me"];

export const LOGIN_PATH = "/login";

/** URL of a team's page. */
export function teamPath(teamId: string): string {
  return `/teams/${encodeURIComponent(teamId)}`;
}

/** URL of a team's Activity page (the audit trail, admins only). */
export function activityPath(teamId: string): string {
  return `${teamPath(teamId)}/activity`;
}

/** URL of one meeting: the live meeting while it runs, its summary once it has ended. */
export function meetingPath(teamId: string, meetingId: string): string {
  return `${teamPath(teamId)}/meetings/${encodeURIComponent(meetingId)}`;
}

/**
 * URL of the user's first team: where `/` and a successful sign-in land.
 * `/` when the user has no team, which the home page then explains.
 */
export function firstTeamPath(me: Me): string {
  const first = me.teams[0];
  return first ? teamPath(first.id) : "/";
}
