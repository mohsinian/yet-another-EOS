import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { client } from "@/lib/api/client";
import { conflictCurrent, unwrap } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { queryKeys, type IssueStatus } from "./keys";

type Issue = components["schemas"]["Issue"];

/** One Issue list: open in meeting order, or solved newest first (`GET …/issues?status=`). */
export function useIssues(teamId: string, status: IssueStatus) {
  return useQuery({
    queryKey: queryKeys.issues(teamId, status),
    queryFn: () =>
      unwrap(
        client.GET("/api/teams/{team_id}/issues", {
          params: { path: { team_id: teamId }, query: { status } },
        }),
      ),
  });
}

export type CreateIssueInput = {
  title: string;
  priority: number | null;
};

/** Create an Issue owned by the caller (`POST …/issues`). */
export function useCreateIssue(teamId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: ["team", teamId, "createIssue"],
    mutationFn: ({ title, priority }: CreateIssueInput) =>
      unwrap(
        client.POST("/api/teams/{team_id}/issues", {
          params: { path: { team_id: teamId } },
          body: { title, priority },
        }),
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.resource(teamId, "issues") });
    },
  });
}

export type SolveIssueInput = {
  issueId: string;
  resolutionNote: string;
};

/** Solve an Issue with a resolution note (`POST …/issues/{id}/solve`). */
export function useSolveIssue(teamId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: ["team", teamId, "solveIssue"],
    mutationFn: ({ issueId, resolutionNote }: SolveIssueInput) =>
      unwrap(
        client.POST("/api/teams/{team_id}/issues/{issue_id}/solve", {
          params: { path: { team_id: teamId, issue_id: issueId } },
          body: { resolution_note: resolutionNote },
        }),
      ),
    onSuccess: () => {
      // Solving frees the Issue's Scorecard cell, so refetch that too.
      void queryClient.invalidateQueries({ queryKey: queryKeys.resource(teamId, "issues") });
      void queryClient.invalidateQueries({ queryKey: queryKeys.scorecard(teamId) });
    },
  });
}

export type AddIssueTodoInput = {
  issueId: string;
  title: string;
  ownerId: string;
};

/** Add a To-Do to an Issue, due in seven days (`POST …/issues/{id}/todos`). */
export function useAddIssueTodo(teamId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: ["team", teamId, "addIssueTodo"],
    mutationFn: ({ issueId, title, ownerId }: AddIssueTodoInput) =>
      unwrap(
        client.POST("/api/teams/{team_id}/issues/{issue_id}/todos", {
          params: { path: { team_id: teamId, issue_id: issueId } },
          body: { title, owner_id: ownerId },
        }),
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.resource(teamId, "todos") });
      void queryClient.invalidateQueries({ queryKey: queryKeys.resource(teamId, "issues") });
    },
  });
}

export type UpdateIssuePriorityInput = {
  issueId: string;
  /** The new priority, or null to clear it. */
  priority: number | null;
  /** The Issue version you last saw; a 412 means someone else changed it first. */
  ifMatch?: number;
};

/** Set or clear an open Issue's priority (`PATCH …/issues/{id}`). */
export function useUpdateIssuePriority(teamId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: ["team", teamId, "updateIssuePriority"],
    mutationFn: ({ issueId, priority, ifMatch }: UpdateIssuePriorityInput) =>
      unwrap(
        client.PATCH("/api/teams/{team_id}/issues/{issue_id}", {
          params: { path: { team_id: teamId, issue_id: issueId } },
          body: { priority },
          headers: ifMatch === undefined ? undefined : { "If-Match": `"${ifMatch}"` },
        }),
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.resource(teamId, "issues") });
    },
    onError: (error, { issueId }) => {
      // A stale If-Match: replace the Issue in the cached open list with the server's
      // current one, so the component offers the fresher version. Other errors leave it alone.
      const current = conflictCurrent<Issue>(error);
      if (!current) return;
      queryClient.setQueryData<Issue[]>(queryKeys.issues(teamId, "open"), (list) =>
        list?.map((issue) => (issue.id === issueId ? current : issue)),
      );
    },
  });
}
