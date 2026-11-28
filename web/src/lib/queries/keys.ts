/** The two Issue list filters (`GET /api/teams/{team_id}/issues?status=`). */
export type IssueStatus = "open" | "solved";

/**
 * A group of team data the SSE stream can ask the browser to refetch.
 * Matches the API's `Resource` names, which it does not publish in OpenAPI.
 */
export type TeamResource = "scorecard" | "issues" | "todos" | "rocks";

/**
 * TanStack Query keys. Every key is declared here so a hook and anything that
 * invalidates its cache (a mutation, an SSE event) cannot drift apart.
 */
export const queryKeys = {
  /** The signed-in user and their teams (`GET /api/me`). */
  me: ["me"],
  /** Seeded users for the sign-in screen (`GET /api/auth/users`). */
  loginUsers: ["auth", "users"],
  /** Prefix of every query about one team, so one call can invalidate the whole team. */
  team: (teamId: string) => ["team", teamId] as const,
  /** The team page's foundation: members, owner candidates, viewer rights, company time. */
  teamDetail: (teamId: string) => ["team", teamId, "detail"] as const,
  /** The Scorecard: 13 weeks of cells for every Measurable. */
  scorecard: (teamId: string) => ["team", teamId, "scorecard"] as const,
  /** One Issue list filter; both filters share the `issues` prefix. */
  issues: (teamId: string, status: IssueStatus) => ["team", teamId, "issues", status] as const,
  /** Every To-Do of the team (open and done; the UI splits them). */
  todos: (teamId: string) => ["team", teamId, "todos", "all"] as const,
  /** The To-Do completion rate of the default (last closed) week. */
  todoCompletion: (teamId: string) => ["team", teamId, "todos", "completion"] as const,
  /** The team's Rocks for the current quarter. */
  rocks: (teamId: string) => ["team", teamId, "rocks"] as const,
  /** The team's running meeting, or null when none is running. */
  activeMeeting: (teamId: string) => ["team", teamId, "meeting", "active"] as const,
  /** One meeting's state, running or ended (meeting ids are never "active"). */
  meeting: (teamId: string, meetingId: string) => ["team", teamId, "meeting", meetingId] as const,
  /** The frozen summary of an ended meeting. */
  meetingSummary: (teamId: string, meetingId: string) =>
    ["team", teamId, "meeting", meetingId, "summary"] as const,
  /** The team's audit trail, one page at a time (`GET …/audit`, admins only). */
  activity: (teamId: string) => ["team", teamId, "activity"] as const,
  /** Prefix for one live resource, as named by the SSE `invalidate` event. */
  resource: (teamId: string, resource: TeamResource) => ["team", teamId, resource] as const,
} as const;
