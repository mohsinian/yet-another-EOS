"use client";

import { MessageSquareWarningIcon, PlusIcon } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import { ErrorState } from "@/components/common/error-state";
import { EmptyState } from "@/components/common/empty-state";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { errorMessage } from "@/lib/api/errors";
import { useChangeHighlight } from "@/lib/change-highlight";
import type { components } from "@/lib/api/schema";
import { useIssues } from "@/lib/queries/issues";
import type { IssueStatus } from "@/lib/queries/keys";
import { useTeam } from "@/lib/queries/team";
import { AddTodoDialog } from "./add-todo-dialog";
import { IssueRow } from "./issue-row";
import { NewIssueDialog } from "./new-issue-dialog";
import { SectionCard } from "./section-card";
import { SolveIssueDialog } from "./solve-issue-dialog";

type Issue = components["schemas"]["Issue"];

/** Which of the three dialogs is open, if any. The section owns them all. */
type DialogState =
  | { kind: "new" }
  | { kind: "solve"; issue: Issue }
  | { kind: "todo"; issue: Issue }
  | null;

/**
 * The Issues section: the open list in meeting order and the solved list, with the
 * New Issue, Solve and Add To-Do dialogs. Loads (and fails) on its own.
 */
export function IssuesSection({ teamId }: { teamId: string }) {
  const openQuery = useIssues(teamId, "open");
  const solvedQuery = useIssues(teamId, "solved");
  const team = useTeam(teamId);

  const [tab, setTab] = useState<IssueStatus>("open");
  const [dialog, setDialog] = useState<DialogState>(null);
  // The Issue the dialog shows, kept after `dialog` clears so the dialog stays
  // mounted for its closing transition. Adjusting state during render is React's
  // documented way to track a prop-derived value.
  const [dialogIssue, setDialogIssue] = useState<Issue | null>(null);
  const requestedIssue = dialog && "issue" in dialog ? dialog.issue : null;
  if (requestedIssue !== null && requestedIssue !== dialogIssue) {
    setDialogIssue(requestedIssue);
  }

  const canWrite = team.data?.viewer.can_write ?? false;

  const listRef = useRef<HTMLUListElement>(null);
  // One highlight tracker per tab, so switching tabs does not flash every row:
  // each list only flashes what changed since it was last visible.
  const openEntries = useMemo(
    () =>
      openQuery.data
        ? new Map(openQuery.data.map((issue) => [issue.id, `${issue.priority}|${issue.title}`]))
        : undefined,
    [openQuery.data],
  );
  const solvedEntries = useMemo(
    () =>
      solvedQuery.data
        ? new Map(solvedQuery.data.map((issue) => [issue.id, `${issue.priority}|${issue.title}`]))
        : undefined,
    [solvedQuery.data],
  );
  useChangeHighlight(listRef, tab === "open" ? openEntries : undefined);
  useChangeHighlight(listRef, tab === "solved" ? solvedEntries : undefined);

  const openCount = openQuery.data?.length;
  const solvedCount = solvedQuery.data?.length;

  return (
    <SectionCard
      id="issues"
      title="Issues"
      icon={MessageSquareWarningIcon}
      actions={
        <>
          <Tabs value={tab} onValueChange={(value) => setTab(value as IssueStatus)}>
            <TabsList>
              <TabsTrigger value="open">Open{openCount !== undefined ? ` · ${openCount}` : ""}</TabsTrigger>
              <TabsTrigger value="solved">
                Solved{solvedCount !== undefined ? ` · ${solvedCount}` : ""}
              </TabsTrigger>
            </TabsList>
          </Tabs>
          {canWrite && (
            <Button size="sm" onClick={() => setDialog({ kind: "new" })}>
              <PlusIcon aria-hidden="true" />
              New Issue
            </Button>
          )}
        </>
      }
    >
      <IssuesBody
        teamId={teamId}
        tab={tab}
        openQuery={openQuery}
        solvedQuery={solvedQuery}
        team={team}
        canWrite={canWrite}
        listRef={listRef}
        onSolve={(issue) => setDialog({ kind: "solve", issue })}
        onAddTodo={(issue) => setDialog({ kind: "todo", issue })}
      />

      <NewIssueDialog
        teamId={teamId}
        open={dialog?.kind === "new"}
        onOpenChange={handleDialogChange(setDialog)}
      />
      {dialogIssue && (
        <SolveIssueDialog
          teamId={teamId}
          issue={dialogIssue}
          open={dialog?.kind === "solve"}
          onOpenChange={handleDialogChange(setDialog)}
        />
      )}
      {dialogIssue && (
        <AddTodoDialog
          teamId={teamId}
          issue={dialogIssue}
          open={dialog?.kind === "todo"}
          onOpenChange={handleDialogChange(setDialog)}
        />
      )}
    </SectionCard>
  );
}

/** Closing any dialog clears the section's dialog state. */
function handleDialogChange(setDialog: (dialog: DialogState | null) => void) {
  return (open: boolean) => {
    if (!open) setDialog(null);
  };
}

type IssuesBodyProps = {
  teamId: string;
  tab: IssueStatus;
  openQuery: ReturnType<typeof useIssues>;
  solvedQuery: ReturnType<typeof useIssues>;
  team: ReturnType<typeof useTeam>;
  canWrite: boolean;
  listRef: React.RefObject<HTMLUListElement | null>;
  onSolve: (issue: Issue) => void;
  onAddTodo: (issue: Issue) => void;
};

function IssuesBody({
  teamId,
  tab,
  openQuery,
  solvedQuery,
  team,
  canWrite,
  listRef,
  onSolve,
  onAddTodo,
}: IssuesBodyProps) {
  const activeQuery = tab === "open" ? openQuery : solvedQuery;
  const issues = activeQuery.data;

  if (activeQuery.isPending || team.isPending) return <IssuesSkeleton />;
  if (activeQuery.isError) {
    return (
      <ErrorState
        title="Couldn't load Issues"
        message={errorMessage(activeQuery.error)}
        onRetry={() => void activeQuery.refetch()}
        isRetrying={activeQuery.isFetching}
      />
    );
  }
  // The rows need the company time zone; without the team data the page is
  // already switching to its own error state.
  const timezone = team.data?.context.timezone;
  if (!issues || !timezone) return <IssuesSkeleton />;

  if (issues.length === 0) {
    return tab === "open" ? (
      <EmptyState title="No open Issues" message="Add one, or use Make it an Issue on an off-track score." />
    ) : (
      <EmptyState title="No solved Issues yet" />
    );
  }

  return (
    <ul ref={listRef} className="divide-y">
      {issues.map((issue, index) => (
        <IssueRow
          key={issue.id}
          teamId={teamId}
          issue={issue}
          position={tab === "open" ? index + 1 : undefined}
          canWrite={canWrite}
          timezone={timezone}
          onSolve={onSolve}
          onAddTodo={onAddTodo}
        />
      ))}
    </ul>
  );
}

/** Same shape as a two-line row, so nothing jumps when the data arrives. */
function IssuesSkeleton() {
  return (
    <div role="status" aria-label="Loading Issues">
      <ul className="divide-y">
        {Array.from({ length: 5 }, (_, index) => (
          <li key={index} className="flex items-start gap-2.5 px-4 py-2.5">
            <Skeleton className="mt-0.5 h-4 w-5" />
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
