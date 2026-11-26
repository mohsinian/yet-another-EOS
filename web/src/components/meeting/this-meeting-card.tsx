"use client";

import { ListChecksIcon } from "lucide-react";
import { useMemo, useRef } from "react";
import { ErrorState } from "@/components/common/error-state";
import { SectionCard } from "@/components/team/section-card";
import { Skeleton } from "@/components/ui/skeleton";
import { errorMessage } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { useChangeHighlight } from "@/lib/change-highlight";
import { formatPlainDate, formatTime } from "@/lib/format";
import { useIssues } from "@/lib/queries/issues";
import type { MeetingState } from "@/lib/queries/meetings";
import { useTodos } from "@/lib/queries/todos";

type TeamDetail = components["schemas"]["TeamDetail"];
type Todo = components["schemas"]["Todo"];
type Issue = components["schemas"]["Issue"];

type ThisMeetingCardProps = {
  team: TeamDetail;
  meeting: MeetingState;
};

/**
 * What this meeting has produced so far, live: the To-Dos added and the Issues
 * solved since it started. Sits next to the IDS list and again in Conclude.
 */
export function ThisMeetingCard({ team, meeting }: ThisMeetingCardProps) {
  const todosQuery = useTodos(team.id);
  const solvedQuery = useIssues(team.id, "solved");
  const timezone = team.context.timezone;
  const startedMs = Date.parse(meeting.started_at);

  const meetingTodos = useMemo(
    () =>
      (todosQuery.data ?? [])
        .filter((todo) => Date.parse(todo.created_at) >= startedMs)
        .sort((a, b) => Date.parse(a.created_at) - Date.parse(b.created_at)),
    [todosQuery.data, startedMs],
  );
  const solvedIssues = useMemo(
    () =>
      (solvedQuery.data ?? [])
        .filter((issue) => issue.solved_at !== null && Date.parse(issue.solved_at) >= startedMs)
        .sort((a, b) => Date.parse(a.solved_at ?? "") - Date.parse(b.solved_at ?? "")),
    [solvedQuery.data, startedMs],
  );

  const listRef = useRef<HTMLDivElement>(null);
  // Undefined until both lists have loaded: the highlight's first run never flashes
  // (that's just the page loading), so rows must not appear through an empty map.
  const signatures = useMemo(() => {
    if (!todosQuery.data || !solvedQuery.data) return undefined;
    const map = new Map<string, string>();
    for (const todo of meetingTodos) map.set(todo.id, todo.id);
    for (const issue of solvedIssues) map.set(issue.id, issue.id);
    return map;
  }, [todosQuery.data, solvedQuery.data, meetingTodos, solvedIssues]);
  useChangeHighlight(listRef, signatures);

  return (
    <SectionCard id="this-meeting" title="This meeting" icon={ListChecksIcon}>
      <div ref={listRef} className="flex flex-col">
        <h3 className="px-4 pt-3 text-xs font-medium uppercase tracking-wide text-muted-foreground">
          To-Dos added{todosQuery.data ? ` · ${meetingTodos.length}` : ""}
        </h3>
        <TodoRows query={todosQuery} todos={meetingTodos} />
        <h3 className="px-4 pt-3 text-xs font-medium uppercase tracking-wide text-muted-foreground">
          Issues solved{solvedQuery.data ? ` · ${solvedIssues.length}` : ""}
        </h3>
        <IssueRows query={solvedQuery} issues={solvedIssues} timezone={timezone} />
      </div>
    </SectionCard>
  );
}

type TodoRowsProps = {
  query: ReturnType<typeof useTodos>;
  todos: Todo[];
};

function TodoRows({ query, todos }: TodoRowsProps) {
  if (query.isPending) return <ListSkeleton />;
  if (query.isError) {
    return (
      <ErrorState
        title="Couldn't load this meeting's To-Dos"
        message={errorMessage(query.error)}
        onRetry={() => void query.refetch()}
        isRetrying={query.isFetching}
        className="py-6"
      />
    );
  }
  if (todos.length === 0) {
    return (
      <p className="px-4 py-3 text-sm text-muted-foreground">
        No To-Dos yet. Add them from an Issue with Add To-Do.
      </p>
    );
  }
  return (
    <ul className="divide-y">
      {todos.map((todo) => {
        const meta = [
          todo.owner.name,
          `Due ${formatPlainDate(todo.due_date, { weekday: true })}`,
          todo.source_issue ? `↳ ${todo.source_issue.title}` : null,
        ]
          .filter(Boolean)
          .join(" · ");
        return (
          <li key={todo.id} data-change-key={todo.id} className="px-4 py-2.5">
            <p className="text-sm">{todo.title}</p>
            <p className="truncate text-xs text-muted-foreground">{meta}</p>
          </li>
        );
      })}
    </ul>
  );
}

type IssueRowsProps = {
  query: ReturnType<typeof useIssues>;
  issues: Issue[];
  timezone: string;
};

function IssueRows({ query, issues, timezone }: IssueRowsProps) {
  if (query.isPending) return <ListSkeleton />;
  if (query.isError) {
    return (
      <ErrorState
        title="Couldn't load this meeting's Issues"
        message={errorMessage(query.error)}
        onRetry={() => void query.refetch()}
        isRetrying={query.isFetching}
        className="py-6"
      />
    );
  }
  if (issues.length === 0) {
    return <p className="px-4 py-3 text-sm text-muted-foreground">None yet.</p>;
  }
  return (
    <ul className="divide-y">
      {issues.map((issue) => (
        <li key={issue.id} data-change-key={issue.id} className="px-4 py-2.5">
          <p className="text-sm">{issue.title}</p>
          <p className="truncate text-xs text-muted-foreground">
            Solved {issue.solved_at ? formatTime(issue.solved_at, timezone) : ""}
          </p>
        </li>
      ))}
    </ul>
  );
}

function ListSkeleton() {
  return (
    <div className="flex flex-col gap-2 px-4 py-3">
      <Skeleton className="h-10" />
      <Skeleton className="h-10" />
    </div>
  );
}
