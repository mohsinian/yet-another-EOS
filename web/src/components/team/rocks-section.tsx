"use client";

import {
  CircleCheckIcon,
  CircleIcon,
  FlagIcon,
  PlusIcon,
  TargetIcon,
  TriangleAlertIcon,
} from "lucide-react";
import { toast } from "sonner";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import type { components } from "@/lib/api/schema";
import { errorMessage } from "@/lib/api/errors";
import { revealElement } from "@/lib/change-highlight";
import { formatPlainDate } from "@/lib/format";
import { useMakeIssueFromRock, useRocks } from "@/lib/queries/rocks";
import { useTeam } from "@/lib/queries/team";
import { RockStatusBadge, rockStatusText } from "./status";
import { SectionCard } from "./section-card";

type Rock = components["schemas"]["Rock"];
type Milestone = components["schemas"]["Milestone"];

/** "2026-Q4" -> "Q4 2026" (the raw quarter string as a fallback). */
function quarterLabel(quarter: string): string {
  const match = /^(\d{4})-Q([1-4])$/.exec(quarter);
  return match ? `Q${match[2]} ${match[1]}` : quarter;
}

/** The team's Rocks for the current quarter, read-only for everyone. */
export function RocksSection({ teamId }: { teamId: string }) {
  const rocks = useRocks(teamId);
  const team = useTeam(teamId);
  const quarter = team.data?.context.current_quarter;
  const canWrite = team.data?.viewer.can_write ?? false;

  return (
    <SectionCard
      id="rocks"
      title="Rocks"
      icon={TargetIcon}
      meta={quarter ? quarterLabel(quarter) : undefined}
    >
      {rocks.isPending ? (
        <RocksSkeleton />
      ) : rocks.isError || !rocks.data ? (
        <ErrorState
          title="Couldn't load the Rocks"
          message={errorMessage(rocks.error)}
          onRetry={() => void rocks.refetch()}
          isRetrying={rocks.isFetching}
        />
      ) : rocks.data.length === 0 ? (
        <EmptyState title="No Rocks this quarter." />
      ) : (
        <Accordion multiple>
          {rocks.data.map((rock) => (
            <RockItem key={rock.id} rock={rock} teamId={teamId} canWrite={canWrite} />
          ))}
        </Accordion>
      )}
    </SectionCard>
  );
}

function RockItem({
  rock,
  teamId,
  canWrite,
}: {
  rock: Rock;
  teamId: string;
  canWrite: boolean;
}) {
  const makeIssue = useMakeIssueFromRock(teamId);

  // The status moved from what the owner set: one muted line says why.
  const explanation =
    rock.status !== rock.set_status
      ? `Set as ${rockStatusText(rock.set_status)} · ${rockStatusText(rock.status)} because a milestone is past due`
      : undefined;

  function handleMakeIssue() {
    makeIssue.mutate(
      { rockId: rock.id },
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
    <AccordionItem value={rock.id}>
      <AccordionTrigger className="px-4">
        <span className="flex min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-1 pr-2 text-left">
          <span className="min-w-0 flex-1 basis-44 text-sm font-medium [overflow-wrap:anywhere]">
            {rock.title}
          </span>
          <span className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
            <span>{rock.owner.name}</span>
            <RockStatusBadge status={rock.status} />
            {rock.open_issue_id && (
              <FlagIcon
                className="size-3.5 fill-current text-primary"
                role="img"
                aria-label="Issue open"
              />
            )}
            <Progress
              value={rock.progress_percent}
              aria-label={`${rock.title} progress`}
              className="w-28 [&_[data-slot=progress-indicator]]:transition-[width] [&_[data-slot=progress-indicator]]:duration-300 [&_[data-slot=progress-indicator]]:ease-out"
            />
            <span className="w-10 text-right text-foreground tabular-nums">{rock.progress_percent}%</span>
          </span>
          {explanation && (
            <span className="w-full text-xs font-normal text-muted-foreground">{explanation}</span>
          )}
        </span>
      </AccordionTrigger>
      <AccordionContent>
        {rock.milestones.length === 0 ? (
          <p className="px-4 py-1 text-xs text-muted-foreground">No milestones.</p>
        ) : (
          <ul>
            {rock.milestones.map((milestone) => (
              <MilestoneRow key={milestone.id} milestone={milestone} />
            ))}
          </ul>
        )}
        <div className="px-4 pt-1 pb-2">
          {rock.open_issue_id ? (
            <Badge
              variant="outline"
              className="hover:bg-muted"
              render={
                <button
                  type="button"
                  onClick={() => revealElement(`issue-${rock.open_issue_id}`, "issues")}
                />
              }
            >
              <FlagIcon className="fill-current" aria-hidden="true" />
              Issue open
            </Badge>
          ) : (
            canWrite &&
            rock.status === "off_track" && (
              <Button
                variant="outline"
                size="sm"
                disabled={makeIssue.isPending}
                onClick={handleMakeIssue}
              >
                <span className="relative inline-flex" aria-hidden="true">
                  <FlagIcon aria-hidden="true" />
                  <PlusIcon className="absolute -right-1 -bottom-1 size-2.5" aria-hidden="true" />
                </span>
                Make it an Issue
              </Button>
            )
          )}
        </div>
      </AccordionContent>
    </AccordionItem>
  );
}

function MilestoneRow({ milestone }: { milestone: Milestone }) {
  return (
    <li className="flex items-center gap-2 px-4 py-1.5 text-sm">
      {milestone.done ? (
        <CircleCheckIcon
          className="size-3.5 shrink-0 text-status-on-track-foreground"
          aria-hidden="true"
        />
      ) : (
        <CircleIcon className="size-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
      )}
      <span className="sr-only">{milestone.done ? "Done" : "Not done"}:</span>
      <span className="min-w-0 flex-1 [overflow-wrap:anywhere]">{milestone.title}</span>
      {milestone.past_due && (
        <Badge variant="destructive">
          <TriangleAlertIcon aria-hidden="true" />
          Past due
        </Badge>
      )}
      <span className="shrink-0 text-xs text-muted-foreground">
        {formatPlainDate(milestone.due_date, { weekday: true })}
      </span>
    </li>
  );
}

/** 4 trigger rows, the rough shape of the list, so nothing jumps. */
function RocksSkeleton() {
  return (
    <div role="status" aria-label="Loading Rocks" className="px-4 py-2.5">
      <div className="space-y-3">
        {Array.from({ length: 4 }, (_, index) => (
          <div key={index} className="flex flex-wrap items-center gap-3">
            <Skeleton className="h-5 w-44" />
            <Skeleton className="h-4 w-20" />
            <Skeleton className="h-5 w-16 rounded-full" />
            <Skeleton className="h-1 w-28" />
            <Skeleton className="h-4 w-8" />
          </div>
        ))}
      </div>
    </div>
  );
}
