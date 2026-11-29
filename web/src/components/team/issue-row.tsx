"use client";

import { FlagIcon, ListTodoIcon, TargetIcon } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { revealElement } from "@/lib/change-highlight";
import { formatDateTime, formatDateTimeLong, issueSourceLabel } from "@/lib/format";
import type { components } from "@/lib/api/schema";
import { PrioritySelect, priorityLabel } from "./priority-select";

type Issue = components["schemas"]["Issue"];

type IssueRowProps = {
  teamId: string;
  issue: Issue;
  /** 1-based position in the open list. Solved rows have none. */
  position?: number;
  canWrite: boolean;
  /** The team's company time zone, for every date shown. */
  timezone: string;
  /** Opens the Solve dialog for this Issue. */
  onSolve: (issue: Issue) => void;
  /** Opens the Add To-Do dialog for this Issue. */
  onAddTodo: (issue: Issue) => void;
};

/** One Issue of the list: open (with priority and row actions) or solved (with its note). */
export function IssueRow({
  teamId,
  issue,
  position,
  canWrite,
  timezone,
  onSolve,
  onAddTodo,
}: IssueRowProps) {
  const solvedAt = issue.solved_at;
  const isSolved = solvedAt !== null;
  const source = issue.source;
  /** The chip jumps back to the source: its section when it is on the other tab. */
  const revealSource = () => {
    if (!source) return;
    if (source.kind === "rock") revealElement("rocks");
    else if (source.kind === "todo") revealElement(`todo-${source.todo_id}`, "todos");
    else revealElement("scorecard");
  };

  return (
    <li
      id={`issue-${issue.id}`}
      data-change-key={issue.id}
      className="flex items-start gap-2.5 px-4 py-2.5"
    >
      {position !== undefined && (
        <span className="w-5 shrink-0 pt-1 text-sm text-muted-foreground tabular-nums">
          {position}
        </span>
      )}
      {/* Content on the left, controls in one column on the right (below it on phones). */}
      <div className="flex min-w-0 flex-1 flex-col gap-2 sm:flex-row sm:items-start sm:gap-3">
        <div className="min-w-0 flex-1 pt-0.5">
          <p className="text-sm break-words">{issue.title}</p>
          <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
            <span>{issue.owner.name}</span>
            <span aria-hidden="true">·</span>
            <Tooltip>
              <TooltipTrigger
                render={
                  <time dateTime={issue.created_at} className="cursor-default">
                    {formatDateTime(issue.created_at, timezone)}
                  </time>
                }
              />
              <TooltipContent>{formatDateTimeLong(issue.created_at, timezone)}</TooltipContent>
            </Tooltip>
            {source && (
              <>
                <span aria-hidden="true">·</span>
                {/* Came from a source: the chip jumps back to it (its section when on the other tab). */}
                <Badge
                  variant="outline"
                  className="hover:bg-muted"
                  render={<button type="button" onClick={revealSource} />}
                >
                  {source.kind === "rock" ? (
                    <TargetIcon aria-hidden="true" />
                  ) : source.kind === "todo" ? (
                    <ListTodoIcon aria-hidden="true" />
                  ) : (
                    <FlagIcon aria-hidden="true" />
                  )}
                  {issueSourceLabel(source)}
                </Badge>
              </>
            )}
          </div>
          {isSolved && (
            <p className="mt-1.5 text-sm whitespace-pre-wrap break-words">
              &ldquo;{issue.resolution_note}&rdquo;
            </p>
          )}
        </div>
        <div className="flex shrink-0 flex-wrap items-center gap-1.5 sm:justify-end">
          {isSolved ? (
            <span className="text-xs text-muted-foreground">
              Solved {formatDateTime(solvedAt, timezone)}
            </span>
          ) : canWrite ? (
            <PrioritySelect teamId={teamId} issue={issue} />
          ) : (
            <Badge
              variant="secondary"
              aria-label={issue.priority === null ? "No priority" : `Priority ${issue.priority}`}
            >
              {priorityLabel(issue.priority)}
            </Badge>
          )}
          {canWrite && (
            <Button variant="outline" size="sm" onClick={() => onAddTodo(issue)}>
              Add To-Do
            </Button>
          )}
          {canWrite && !isSolved && (
            <Button variant="outline" size="sm" onClick={() => onSolve(issue)}>
              Solve
            </Button>
          )}
        </div>
      </div>
    </li>
  );
}
