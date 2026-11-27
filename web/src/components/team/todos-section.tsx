"use client";

import { CheckIcon, ListTodoIcon, XIcon } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { errorMessage } from "@/lib/api/errors";
import { useChangeHighlight } from "@/lib/change-highlight";
import type { components } from "@/lib/api/schema";
import { formatWeekRange } from "@/lib/format";
import { useTeam } from "@/lib/queries/team";
import { useTodoCompletion, useTodos } from "@/lib/queries/todos";
import { SectionCard } from "./section-card";
import { TodoRow } from "./todo-row";

type TodoCompletion = components["schemas"]["TodoCompletion"];

/**
 * The To-Dos section: open To-Dos in due-date order and the done list, with the
 * last closed week's completion rate in the header. Loads (and fails) on its own;
 * a completion-rate error only hides the header meta.
 */
export function TodosSection({ teamId }: { teamId: string }) {
  const todosQuery = useTodos(teamId);
  const completionQuery = useTodoCompletion(teamId);
  const team = useTeam(teamId);

  // One query for both tabs: open is `done_at === null` (API order = due date),
  // done is the rest (API order = most recently done first).
  const todos = todosQuery.data;
  const openTodos = useMemo(() => todos?.filter((todo) => todo.done_at === null), [todos]);
  const doneTodos = useMemo(() => todos?.filter((todo) => todo.done_at !== null), [todos]);

  const [tab, setTab] = useState<"open" | "done">("open");

  const listRef = useRef<HTMLUListElement>(null);
  // One highlight tracker per tab, so switching tabs does not flash every row.
  const openEntries = useMemo(
    () =>
      openTodos && new Map(openTodos.map((todo) => [todo.id, `${todo.done_at}|${todo.title}`])),
    [openTodos],
  );
  const doneEntries = useMemo(
    () =>
      doneTodos && new Map(doneTodos.map((todo) => [todo.id, `${todo.done_at}|${todo.title}`])),
    [doneTodos],
  );
  useChangeHighlight(listRef, tab === "open" ? openEntries : undefined);
  useChangeHighlight(listRef, tab === "done" ? doneEntries : undefined);

  return (
    <SectionCard
      id="todos"
      title="To-Dos"
      icon={ListTodoIcon}
      meta={
        completionQuery.isPending ? (
          <Skeleton className="h-4 w-48" aria-label="Loading completion rate" />
        ) : completionQuery.data ? (
          <CompletionText data={completionQuery.data} />
        ) : null
      }
      actions={
        <Tabs value={tab} onValueChange={(value) => setTab(value as "open" | "done")}>
          <TabsList>
            <TabsTrigger value="open">
              Open{openTodos ? ` · ${openTodos.length}` : ""}
            </TabsTrigger>
            <TabsTrigger value="done">
              Done{doneTodos ? ` · ${doneTodos.length}` : ""}
            </TabsTrigger>
          </TabsList>
        </Tabs>
      }
    >
      {todosQuery.isPending || team.isPending ? (
        <TodosSkeleton />
      ) : todosQuery.isError ? (
        <ErrorState
          title="Couldn't load To-Dos"
          message={errorMessage(todosQuery.error)}
          onRetry={() => void todosQuery.refetch()}
          isRetrying={todosQuery.isFetching}
        />
      ) : !todos || !team.data ? (
        // The rows need the company time zone; without the team data the page is
        // already switching to its own error state.
        <TodosSkeleton />
      ) : tab === "open" ? (
        openTodos && openTodos.length > 0 ? (
          <ul ref={listRef} className="divide-y">
            {openTodos.map((todo) => (
              <TodoRow
                key={todo.id}
                teamId={teamId}
                todo={todo}
                canWrite={team.data.viewer.can_write}
                timezone={team.data.context.timezone}
              />
            ))}
          </ul>
        ) : (
          <EmptyState title="Nothing open" />
        )
      ) : doneTodos && doneTodos.length > 0 ? (
        <ul ref={listRef} className="divide-y">
          {doneTodos.map((todo) => (
            <TodoRow
              key={todo.id}
              teamId={teamId}
              todo={todo}
              canWrite={team.data.viewer.can_write}
              timezone={team.data.context.timezone}
            />
          ))}
        </ul>
      ) : (
        <EmptyState title="Nothing done yet" />
      )}
    </SectionCard>
  );
}

/** "Last week (Nov 2–8): 9 of 10 done · 90%" plus a badge that says whether that meets the target. */
function CompletionText({ data }: { data: TodoCompletion }) {
  const { week_start, target_percent, completion } = data;
  if (!completion) {
    return <span>Last week ({formatWeekRange(week_start)}): no To-Dos were due</span>;
  }
  return (
    <span className="flex flex-wrap items-center gap-2">
      <span>
        Last week ({formatWeekRange(week_start)}): {completion.done} of {completion.due} done ·{" "}
        {completion.rate_percent}%
      </span>
      {completion.meets_target ? (
        <Badge className="border-transparent bg-status-on-track text-status-on-track-foreground">
          <CheckIcon aria-hidden="true" />
          meets {target_percent}% target
        </Badge>
      ) : (
        <Badge variant="destructive">
          <XIcon aria-hidden="true" />
          below {target_percent}% target
        </Badge>
      )}
    </span>
  );
}

/** Same shape as the loaded rows, so nothing jumps when the data arrives. */
function TodosSkeleton() {
  return (
    <div role="status" aria-label="Loading To-Dos">
      <ul className="divide-y">
        {Array.from({ length: 5 }, (_, index) => (
          <li key={index} className="flex items-start gap-2.5 px-4 py-2.5">
            <Skeleton className="mt-0.5 size-4 rounded-[4px]" />
            <div className="min-w-0 flex-1 space-y-2">
              <Skeleton className="h-4 w-2/3" />
              <Skeleton className="h-3 w-1/3" />
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
