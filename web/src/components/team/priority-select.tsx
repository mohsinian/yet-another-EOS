"use client";

import { toast } from "sonner";
import { Select, SelectContent, SelectItem, SelectTrigger } from "@/components/ui/select";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { ApiError, conflictCurrent, errorMessage } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { useUpdateIssuePriority } from "@/lib/queries/scorecard";

type Issue = components["schemas"]["Issue"];

/** Every value a priority select can hold; `null` priority is the "none" item. */
export const PRIORITY_VALUES = ["5", "4", "3", "2", "1", "none"] as const;

export type PriorityValue = (typeof PRIORITY_VALUES)[number];

/** The popup items, in the order the design shows them: 5 is the highest priority. */
export const PRIORITY_OPTIONS: ReadonlyArray<{ value: PriorityValue; label: string }> = [
  { value: "5", label: "5 · highest" },
  { value: "4", label: "4" },
  { value: "3", label: "3" },
  { value: "2", label: "2" },
  { value: "1", label: "1 · lowest" },
  { value: "none", label: "No priority" },
];

/** An Issue's priority as a select value (`null` -> "none"). */
export function priorityToValue(priority: number | null): PriorityValue {
  return priority === null ? "none" : (String(priority) as PriorityValue);
}

/** What the compact trigger shows: just the number, or "–" when there is no priority. */
export function priorityLabel(priority: number | null): string {
  return priority === null ? "–" : String(priority);
}

type PrioritySelectProps = {
  teamId: string;
  issue: Issue;
};

/**
 * The priority select on an open Issue row. Picking a value saves at once (with
 * `If-Match`, so a 412 offers "Use mine" instead of silently losing the save).
 */
export function PrioritySelect({ teamId, issue }: PrioritySelectProps) {
  const updatePriority = useUpdateIssuePriority(teamId);

  // While this row's save is in flight, already show the value it is saving.
  const isOwnSave = updatePriority.isPending && updatePriority.variables?.issueId === issue.id;
  const shownPriority = isOwnSave ? (updatePriority.variables?.priority ?? null) : issue.priority;

  function handleChange(value: string | null) {
    if (value === null) return;
    const priority = value === "none" ? null : Number(value);

    updatePriority.mutate(
      { issueId: issue.id, priority, ifMatch: issue.version },
      {
        onError: (error) => {
          // A stale If-Match: the hook already cached the server's current Issue,
          // so the trigger now shows their value. Offer to overwrite it with ours.
          const current = conflictCurrent<Issue>(error);
          if (current) {
            toast.warning(`Someone else changed the priority to ${priorityLabel(current.priority)}.`, {
              action: {
                label: `Use mine (${priorityLabel(issue.priority)})`,
                onClick: () => updatePriority.mutate({ issueId: issue.id, priority }),
              },
            });
            return;
          }
          // The Issue was solved while we were looking at it.
          if (error instanceof ApiError && error.status === 409) {
            toast.error(errorMessage(error));
            return;
          }
          toast.error("Couldn't change the priority", { description: errorMessage(error) });
        },
      },
    );
  }

  return (
    <Select value={priorityToValue(shownPriority)} onValueChange={handleChange}>
      <Tooltip>
        <TooltipTrigger render={<SelectTrigger className="w-16" aria-label="Priority" />}>
          {priorityLabel(shownPriority)}
        </TooltipTrigger>
        <TooltipContent>Priority: 5 is highest</TooltipContent>
      </Tooltip>
      <SelectContent>
        {PRIORITY_OPTIONS.map((option) => (
          <SelectItem key={option.value} value={option.value}>
            {option.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
