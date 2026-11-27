import { useQuery } from "@tanstack/react-query";
import { client } from "@/lib/api/client";
import { unwrap, unwrapResponse } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { queryKeys } from "./keys";

type MeetingState = components["schemas"]["MeetingState"];

/** The team page's foundation: members, owner candidates, viewer rights, company time (`GET /api/teams/{team_id}`). */
export function useTeam(teamId: string) {
  return useQuery({
    queryKey: queryKeys.teamDetail(teamId),
    queryFn: () =>
      unwrap(client.GET("/api/teams/{team_id}", { params: { path: { team_id: teamId } } })),
    staleTime: 60_000,
  });
}

/** The team's running meeting, or null when none is (`GET …/meetings/active`). Phase 4 uses it. */
export function useActiveMeeting(teamId: string) {
  return useQuery({
    queryKey: queryKeys.activeMeeting(teamId),
    queryFn: async () => {
      const { data } = await unwrapResponse(
        client.GET("/api/teams/{team_id}/meetings/active", {
          params: { path: { team_id: teamId } },
        }),
      );
      // The only success status is 200 and its body is `MeetingState | null`;
      // unwrapResponse's NonNullable hides that null, so widen it back here.
      return data as MeetingState | null;
    },
  });
}
