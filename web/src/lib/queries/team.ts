import { useQuery } from "@tanstack/react-query";
import { client } from "@/lib/api/client";
import { unwrap } from "@/lib/api/errors";
import { queryKeys } from "./keys";

/** The team page's foundation: members, owner candidates, viewer rights, company time (`GET /api/teams/{team_id}`). */
export function useTeam(teamId: string) {
  return useQuery({
    queryKey: queryKeys.teamDetail(teamId),
    queryFn: () =>
      unwrap(client.GET("/api/teams/{team_id}", { params: { path: { team_id: teamId } } })),
    staleTime: 60_000,
  });
}
