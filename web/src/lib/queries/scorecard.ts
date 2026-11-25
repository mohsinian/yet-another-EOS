import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { client } from "@/lib/api/client";
import { conflictCurrent, unwrap, unwrapResponse } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { queryKeys } from "./keys";

type Scorecard = components["schemas"]["Scorecard"];
type ScoreCell = components["schemas"]["ScoreCell"];

export type PutScoreInput = {
  measurableId: string;
  weekStart: string;
  /** The new value, or null to clear the cell. */
  value: number | null;
  /** The cell version you last saw; a 412 means someone else saved first. */
  ifMatch?: number;
};

/** The Scorecard: every Measurable with its 13 weeks of cells (`GET …/scorecard`). */
export function useScorecard(teamId: string) {
  return useQuery({
    queryKey: queryKeys.scorecard(teamId),
    queryFn: () =>
      unwrap(client.GET("/api/teams/{team_id}/scorecard", { params: { path: { team_id: teamId } } })),
  });
}

/** `scorecard` with the one matching cell replaced; the rest of the rows keep their identity. */
function withCell(
  scorecard: Scorecard,
  measurableId: string,
  weekStart: string,
  cell: ScoreCell,
): Scorecard {
  return {
    ...scorecard,
    measurables: scorecard.measurables.map((row) =>
      row.id === measurableId
        ? { ...row, cells: row.cells.map((c) => (c.week_start === weekStart ? cell : c)) }
        : row,
    ),
  };
}

/** Enter, change or clear one week's score (`PUT …/measurables/{m}/scores/{week}`). */
export function usePutScore(teamId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: ["team", teamId, "putScore"],
    mutationFn: ({ measurableId, weekStart, value, ifMatch }: PutScoreInput) =>
      unwrap(
        client.PUT("/api/teams/{team_id}/measurables/{measurable_id}/scores/{week_start}", {
          params: { path: { team_id: teamId, measurable_id: measurableId, week_start: weekStart } },
          body: { value },
          headers: ifMatch === undefined ? undefined : { "If-Match": `"${ifMatch}"` },
        }),
      ),
    onSuccess: (cell, { measurableId, weekStart }) => {
      // Show the server's answer in the cell right away, then let the refetch confirm it.
      queryClient.setQueryData<Scorecard>(queryKeys.scorecard(teamId), (current) =>
        current ? withCell(current, measurableId, weekStart, cell) : current,
      );
      void queryClient.invalidateQueries({ queryKey: queryKeys.scorecard(teamId) });
    },
    onError: (error, { measurableId, weekStart }) => {
      // A stale If-Match: cache what the server has now, so the component can offer
      // "save mine anyway". Other errors leave the cache alone.
      const current = conflictCurrent<ScoreCell>(error);
      if (!current) return;
      queryClient.setQueryData<Scorecard>(queryKeys.scorecard(teamId), (currentScorecard) =>
        currentScorecard
          ? withCell(currentScorecard, measurableId, weekStart, current)
          : currentScorecard,
      );
    },
  });
}

export type MakeIssueInput = {
  measurableId: string;
  weekStart: string;
};

/** Make an Issue from an off-track score cell (`POST …/scores/{week}/issue`). */
export function useMakeIssue(teamId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: ["team", teamId, "makeIssue"],
    mutationFn: async ({ measurableId, weekStart }: MakeIssueInput) => {
      const { data: issue, response } = await unwrapResponse(
        client.POST("/api/teams/{team_id}/measurables/{measurable_id}/scores/{week_start}/issue", {
          params: { path: { team_id: teamId, measurable_id: measurableId, week_start: weekStart } },
        }),
      );
      // 200 = the Issue already existed, 201 = a new one was created.
      return { issue, created: response.status === 201 };
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.resource(teamId, "issues") });
      void queryClient.invalidateQueries({ queryKey: queryKeys.scorecard(teamId) });
    },
  });
}
