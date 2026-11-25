import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { client } from "@/lib/api/client";
import { unwrap } from "@/lib/api/errors";
import { queryKeys } from "./keys";

/** Every To-Do of the team, open and done (`GET …/todos?status=all`); the UI splits them. */
export function useTodos(teamId: string) {
  return useQuery({
    queryKey: queryKeys.todos(teamId),
    queryFn: () =>
      unwrap(
        client.GET("/api/teams/{team_id}/todos", {
          params: { path: { team_id: teamId }, query: { status: "all" } },
        }),
      ),
  });
}

/** Share of last closed week's To-Dos done on time (`GET …/todos/completion`). */
export function useTodoCompletion(teamId: string) {
  return useQuery({
    queryKey: queryKeys.todoCompletion(teamId),
    queryFn: () =>
      unwrap(client.GET("/api/teams/{team_id}/todos/completion", { params: { path: { team_id: teamId } } })),
  });
}

export type SetTodoDoneInput = {
  todoId: string;
  done: boolean;
};

/** Mark a To-Do done or undo it (`PATCH …/todos/{id}`). */
export function useSetTodoDone(teamId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: ["team", teamId, "setTodoDone"],
    mutationFn: ({ todoId, done }: SetTodoDoneInput) =>
      unwrap(
        client.PATCH("/api/teams/{team_id}/todos/{todo_id}", {
          params: { path: { team_id: teamId, todo_id: todoId } },
          body: { done },
        }),
      ),
    onSuccess: () => {
      // The `todos` prefix also matches the completion-rate query.
      void queryClient.invalidateQueries({ queryKey: queryKeys.resource(teamId, "todos") });
    },
  });
}
