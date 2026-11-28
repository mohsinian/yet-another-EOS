import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { client } from "@/lib/api/client";
import { unwrap, unwrapResponse } from "@/lib/api/errors";
import { queryKeys } from "./keys";

/** The team's Rocks for the current quarter, with progress and Milestones (`GET …/rocks`). */
export function useRocks(teamId: string) {
  return useQuery({
    queryKey: queryKeys.rocks(teamId),
    queryFn: () => unwrap(client.GET("/api/teams/{team_id}/rocks", { params: { path: { team_id: teamId } } })),
  });
}

export type MakeIssueFromRockInput = {
  rockId: string;
};

/** Make an Issue from an off-track Rock (`POST …/rocks/{id}/issue`). */
export function useMakeIssueFromRock(teamId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: ["team", teamId, "makeIssueFromRock"],
    mutationFn: async ({ rockId }: MakeIssueFromRockInput) => {
      const { data: issue, response } = await unwrapResponse(
        client.POST("/api/teams/{team_id}/rocks/{rock_id}/issue", {
          params: { path: { team_id: teamId, rock_id: rockId } },
        }),
      );
      // 200 = the Issue already existed, 201 = a new one was created.
      return { issue, created: response.status === 201 };
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.resource(teamId, "issues") });
      void queryClient.invalidateQueries({ queryKey: queryKeys.rocks(teamId) });
    },
  });
}
