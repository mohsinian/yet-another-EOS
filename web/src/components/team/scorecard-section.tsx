"use client";

import { CheckIcon, ClockIcon, FlagIcon, GaugeIcon, XIcon } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { Skeleton } from "@/components/ui/skeleton";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useChangeHighlight } from "@/lib/change-highlight";
import { errorMessage } from "@/lib/api/errors";
import { formatGoal, formatWeek, formatWeekRange } from "@/lib/format";
import { useIssues } from "@/lib/queries/issues";
import { useScorecard } from "@/lib/queries/scorecard";
import { useTeam } from "@/lib/queries/team";
import { cn } from "cn";
import { ScoreCell } from "./score-cell";
import { SectionCard } from "./section-card";

/**
 * The Scorecard: every Measurable with its last 13 weeks of cells. Oldest first;
 * the name and Goal columns stay sticky on horizontal scroll, and the table opens
 * scrolled fully right, where the newest weeks are. Writers edit cells in place.
 */
export function ScorecardSection({ teamId }: { teamId: string }) {
  const scorecard = useScorecard(teamId);
  const team = useTeam(teamId);
  const openIssues = useIssues(teamId, "open");
  const canWrite = team.data?.viewer.can_write ?? false;

  const scrollRef = useRef<HTMLDivElement | null>(null);
  const didInitialScroll = useRef(false);

  // Newest weeks are the point of the table: scroll fully right once, on first load.
  useEffect(() => {
    if (!scorecard.data || didInitialScroll.current) return;
    const container = scrollRef.current;
    if (!container) return;
    didInitialScroll.current = true;
    container.scrollLeft = container.scrollWidth;
  }, [scorecard.data]);

  const issueTitles = useMemo(
    () => new Map(openIssues.data?.map((issue) => [issue.id, issue.title])),
    [openIssues.data],
  );

  // "measurableId:weekStart" -> everything a cell can show, so a changed score,
  // status or Issue flashes (see §7), but a refetch of unchanged data doesn't.
  const changeMap = useMemo(() => {
    const data = scorecard.data;
    if (!data) return undefined;
    const map = new Map<string, string>();
    for (const row of data.measurables) {
      for (const cell of row.cells) {
        map.set(`${row.id}:${cell.week_start}`, `${cell.value}|${cell.status}|${cell.open_issue_id}`);
      }
    }
    return map;
  }, [scorecard.data]);
  useChangeHighlight(scrollRef, changeMap);

  const [editing, setEditing] = useState<{ measurableId: string; weekStart: string } | null>(null);

  function startEdit(measurableId: string, weekStart: string) {
    setEditing({ measurableId, weekStart });
  }

  /** Enter moves editing to the same week in the next measurable; Esc just ends it. */
  function finishEdit(move: "next" | "none") {
    setEditing((current) => {
      if (!current || move === "none") return null;
      const rows = scorecard.data?.measurables ?? [];
      const index = rows.findIndex((row) => row.id === current.measurableId);
      const next = index === -1 ? undefined : rows[index + 1];
      return next ? { measurableId: next.id, weekStart: current.weekStart } : null;
    });
  }

  const data = scorecard.data;

  return (
    <SectionCard id="scorecard" title="Scorecard" icon={GaugeIcon} meta="Last 13 weeks">
      {scorecard.isPending ? (
        <ScorecardSkeleton />
      ) : scorecard.isError || !data ? (
        <ErrorState
          title="Couldn't load the Scorecard"
          message={errorMessage(scorecard.error)}
          onRetry={() => void scorecard.refetch()}
          isRetrying={scorecard.isFetching}
        />
      ) : data.measurables.length === 0 ? (
        <EmptyState title="No Measurables yet" />
      ) : (
        <>
          <div ref={scrollRef} className="overflow-x-auto">
            {/* Fixed layout: the 13 weeks share the width evenly; below 74rem the
                container scrolls (name 12rem + goal 3.5rem + 13 weeks x 4.5rem). */}
            <table className="w-full min-w-[74rem] table-fixed border-separate border-spacing-0 text-sm">
              <thead>
                <tr>
                  <th
                    scope="col"
                    className="sticky left-0 z-10 w-48 min-w-48 border-b bg-card px-3 py-1.5 text-left text-xs font-medium text-muted-foreground"
                  >
                    Measurable
                  </th>
                  <th
                    scope="col"
                    className="sticky left-48 z-10 w-14 min-w-14 border-r border-b bg-card px-2 py-1.5 text-left text-xs font-medium text-muted-foreground"
                  >
                    Goal
                  </th>
                  {data.weeks.map((week) => (
                    <th
                      key={week}
                      scope="col"
                      className={cn(
                        "min-w-[4.5rem] border-b bg-card px-2 py-1.5 text-center text-xs font-medium",
                        week === data.last_closed_week && "bg-primary/5",
                      )}
                    >
                      <WeekHeader
                        week={week}
                        caption={
                          week === data.last_closed_week
                            ? "Last closed"
                            : week === data.current_week
                              ? "This week"
                              : ""
                        }
                      />
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.measurables.map((row) => (
                  <tr key={row.id} className="group/row">
                    <th
                      scope="row"
                      className="sticky left-0 z-10 w-48 min-w-48 border-b bg-card px-3 py-1.5 text-left align-middle"
                    >
                      <div className="text-sm font-medium [overflow-wrap:anywhere]">{row.name}</div>
                      <div className="text-xs font-normal text-muted-foreground">
                        {row.owner.name} · {row.unit}
                      </div>
                    </th>
                    <td className="sticky left-48 z-10 w-14 min-w-14 border-r border-b bg-card px-2 py-1.5 align-middle text-xs text-muted-foreground">
                      {formatGoal(row.goal)}
                    </td>
                    {row.cells.map((cell) => (
                      <ScoreCell
                        key={cell.week_start}
                        teamId={teamId}
                        measurable={row}
                        cell={cell}
                        canWrite={canWrite}
                        isEditing={
                          editing?.measurableId === row.id && editing.weekStart === cell.week_start
                        }
                        onStartEdit={() => startEdit(row.id, cell.week_start)}
                        onFinishEdit={finishEdit}
                        openIssueTitle={
                          cell.open_issue_id ? issueTitles.get(cell.open_issue_id) : undefined
                        }
                        isLastClosedWeek={cell.week_start === data.last_closed_week}
                      />
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="flex flex-wrap items-center gap-x-2 gap-y-1 px-4 py-2 text-xs text-muted-foreground">
            <span className="flex items-center gap-1">
              <CheckIcon className="size-3 text-status-on-track-foreground" aria-hidden="true" />
              on track
            </span>
            <span aria-hidden="true">·</span>
            <span className="flex items-center gap-1">
              <XIcon className="size-3 text-status-off-track-foreground" aria-hidden="true" />
              off track
            </span>
            <span aria-hidden="true">·</span>
            <span className="flex items-center gap-1">
              <ClockIcon className="size-3 text-status-pending-foreground" aria-hidden="true" />
              pending
            </span>
            <span aria-hidden="true">·</span>
            <span className="flex items-center gap-1">
              <FlagIcon className="size-3 text-primary" aria-hidden="true" />
              open Issue
            </span>
          </p>
        </>
      )}
    </SectionCard>
  );
}

/** Week header: short date, a tiny caption under it, and the full range as a tooltip. */
function WeekHeader({ week, caption }: { week: string; caption: string }) {
  return (
    <Tooltip>
      <TooltipTrigger
        render={
          <span
            tabIndex={0}
            className="block cursor-help rounded-xs outline-none focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring"
          />
        }
      >
        <span className="block">{formatWeek(week)}</span>
        {/* Fixed-height line, so headers with no caption keep the same height. */}
        <span className="block h-3 text-[10px] font-normal text-muted-foreground">{caption}</span>
      </TooltipTrigger>
      <TooltipContent>{formatWeekRange(week)}</TooltipContent>
    </Tooltip>
  );
}

/** 6 rows × 8 columns, the rough shape of the table, so nothing jumps. */
function ScorecardSkeleton() {
  return (
    <div role="status" aria-label="Loading Scorecard" className="p-1">
      <div className="grid grid-cols-8 gap-1">
        {Array.from({ length: 6 * 8 }, (_, index) => (
          <Skeleton key={index} className="h-11" />
        ))}
      </div>
    </div>
  );
}
