import { useQuery } from "@tanstack/react-query";
import { client } from "@/lib/api/client";
import { unwrap } from "@/lib/api/errors";
import { queryKeys } from "./keys";

/** The team's Rocks for the current quarter, with progress and Milestones (`GET …/rocks`). */
export function useRocks(teamId: string) {
  return useQuery({
    queryKey: queryKeys.rocks(teamId),
    queryFn: () => unwrap(client.GET("/api/teams/{team_id}/rocks", { params: { path: { team_id: teamId } } })),
  });
}
