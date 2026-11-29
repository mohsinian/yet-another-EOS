"use client";

import { CircleCheckIcon, CircleIcon, FlagIcon, PlusIcon, TriangleAlertIcon } from "lucide-react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Checkbox } from "@/components/ui/checkbox";
import { errorMessage } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { revealElement } from "@/lib/change-highlight";
import { formatDateTime, formatPlainDate } from "@/lib/format";
import { useMakeIssueFromTodo, useSetTodoDone } from "@/lib/queries/todos";

type Todo = components["schemas"]["Todo"];

type TodoRowProps = {
  teamId: string;
  todo: Todo;
  canWrite: boolean;
  /** The team's company time zone, for the done time. */
  timezone: string;
};

/**
 * One To-Do of the list, open or done. Writers toggle it with the checkbox; the
 * flip is immediate (from the mutation's variables), the row moves tabs on refetch.
 */
export function TodoRow({ teamId, todo, canWrite, timezone }: TodoRowProps) {
  // A hook per row: the pending override has to be scoped to this To-Do.
  const setDone = useSetTodoDone(teamId);
  const makeIssue = useMakeIssueFromTodo(teamId);
  const isOwnToggle = setDone.isPending && setDone.variables?.todoId === todo.id;
  const done = isOwnToggle ? (setDone.variables?.done ?? false) : todo.done_at !== null;
  const sourceIssue = todo.source_issue;
  const openIssueId = todo.open_issue_id;

  function reportError(error: unknown) {
    toast.error("Couldn't update the To-Do", { description: errorMessage(error) });
  }

  function handleToggle(nextDone: boolean) {
    setDone.mutate(
      { todoId: todo.id, done: nextDone },
      {
        onSuccess: () => {
          if (nextDone) {
            toast("Marked done", {
              description: todo.title,
              action: {
                label: "Undo",
                onClick: () =>
                  setDone.mutate({ todoId: todo.id, done: false }, { onError: reportError }),
              },
            });
          }
          // Un-doing is silent.
        },
        onError: reportError,
      },
    );
  }

  function handleMakeIssue() {
    makeIssue.mutate(
      { todoId: todo.id },
      {
        onSuccess: (result) => {
          toast.success(result.created ? "Issue created" : "Already an Issue", {
            description: result.issue.title,
            action: {
              label: "View",
              onClick: () => revealElement(`issue-${result.issue.id}`, "issues"),
            },
          });
        },
        onError: (mutationError) =>
          toast.error("Couldn't make it an Issue", { description: errorMessage(mutationError) }),
      },
    );
  }

  return (
    <li
      id={`todo-${todo.id}`}
      data-change-key={todo.id}
      className="flex items-start gap-2.5 px-4 py-2.5"
    >
      {canWrite ? (
        <Checkbox
          className="mt-0.5"
          checked={done}
          onCheckedChange={handleToggle}
          aria-label={done ? `Mark ‘${todo.title}’ not done` : `Mark ‘${todo.title}’ done`}
        />
      ) : done ? (
        <CircleCheckIcon className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
      ) : (
        <CircleIcon className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
      )}
      <div className="min-w-0 flex-1">
        <div className="flex items-start justify-between gap-2">
          <p className="text-sm break-words">{todo.title}</p>
          {/* While the toggle is in flight, the right side waits for the refetch. */}
          {isOwnToggle ? null : todo.done_at !== null ? (
            <span className="shrink-0 pt-px text-xs text-muted-foreground">
              Done {formatDateTime(todo.done_at, timezone)}
            </span>
          ) : todo.overdue ? (
            <Badge variant="destructive" className="shrink-0">
              <TriangleAlertIcon aria-hidden="true" />
              Overdue
            </Badge>
          ) : null}
        </div>
        <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
          <span>{todo.owner.name}</span>
          <span aria-hidden="true">·</span>
          <span>Due {formatPlainDate(todo.due_date, { weekday: true })}</span>
          {sourceIssue && (
            <>
              <span aria-hidden="true">·</span>
              {/* Came from an Issue: the chip jumps to it (its section when it is on the other tab). */}
              <Badge
                variant="outline"
                className="hover:bg-muted"
                render={
                  <button
                    type="button"
                    onClick={() => revealElement(`issue-${sourceIssue.id}`, "issues")}
                  />
                }
              >
                ↳ {sourceIssue.title}
              </Badge>
            </>
          )}
          {openIssueId && (
            <>
              <span aria-hidden="true">·</span>
              {/* Made into an Issue: the chip jumps to it (its section when it is on the other tab). */}
              <Badge
                variant="outline"
                className="hover:bg-muted"
                render={
                  <button
                    type="button"
                    onClick={() => revealElement(`issue-${openIssueId}`, "issues")}
                  />
                }
              >
                <FlagIcon className="fill-current" aria-hidden="true" />
                Issue open
              </Badge>
            </>
          )}
          {canWrite && !openIssueId && todo.overdue && todo.done_at === null && (
            <>
              <span aria-hidden="true">·</span>
              <Badge
                variant="outline"
                className="hover:bg-muted"
                render={
                  <button
                    type="button"
                    disabled={makeIssue.isPending}
                    onClick={handleMakeIssue}
                  />
                }
              >
                <span className="relative inline-flex" aria-hidden="true">
                  <FlagIcon className="size-3" aria-hidden="true" />
                  <PlusIcon className="absolute -right-1 -bottom-1 size-2.5" aria-hidden="true" />
                </span>
                Make it an Issue
              </Badge>
            </>
          )}
        </div>
      </div>
    </li>
  );
}
