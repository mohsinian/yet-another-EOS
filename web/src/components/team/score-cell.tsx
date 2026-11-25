"use client";

import { FlagIcon, LoaderCircleIcon, PlusIcon } from "lucide-react";
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { toast } from "sonner";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { revealElement } from "@/lib/change-highlight";
import { conflictCurrent, errorMessage } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { formatScore, formatWeek, parseScoreInput } from "@/lib/format";
import { useMakeIssue, usePutScore } from "@/lib/queries/scorecard";
import { cn } from "cn";
import { MeasurableStatusIcon, SCORE_STATUS_TEXT } from "./status";

type ScoreCellData = components["schemas"]["ScoreCell"];
type MeasurableRowData = components["schemas"]["MeasurableRow"];

type ScoreCellProps = {
  teamId: string;
  measurable: MeasurableRowData;
  cell: ScoreCellData;
  canWrite: boolean;
  /** True while this is the cell being edited (the section owns the editing state). */
  isEditing: boolean;
  onStartEdit: () => void;
  /** Ends editing; "next" opens the same week in the next measurable. */
  onFinishEdit: (move: "next" | "none") => void;
  /** Title of this cell's open Issue, when the open list is loaded. */
  openIssueTitle?: string;
  /** The last closed week is where the meeting works, so its actions stay visible. */
  isLastClosedWeek: boolean;
};

/** What a score input starts as: no thousands separators, so "1234.5". */
function scoreInputValue(value: number | null): string {
  return value === null ? "" : String(value);
}

const STATUS_TINT: Record<ScoreCellData["status"], string> = {
  on_track: "bg-status-on-track",
  off_track: "bg-status-off-track",
  pending: "bg-status-pending",
};

const CELL_BOX =
  "flex h-11 w-full items-center justify-end gap-1.5 pr-6 pl-2 text-sm outline-none";

const CORNER_BUTTON =
  "absolute top-0.5 right-0.5 flex size-5 items-center justify-center rounded-sm text-muted-foreground hover:text-foreground hover:bg-foreground/10 outline-none focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring [&_svg:not([class*='size-'])]:size-3";

/**
 * One Scorecard cell: value + status icon on a tinted background; writers edit it
 * in place, and off-track cells offer "Make it an Issue" at the top-right corner.
 * Renders its own `<td>`, carrying `data-change-key` for the live-change highlight.
 */
export function ScoreCell({
  teamId,
  measurable,
  cell,
  canWrite,
  isEditing,
  onStartEdit,
  onFinishEdit,
  openIssueTitle,
  isLastClosedWeek,
}: ScoreCellProps) {
  const putScore = usePutScore(teamId);
  const makeIssue = useMakeIssue(teamId);

  const buttonRef = useRef<HTMLButtonElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);
  /** The cell version when editing started: sent as If-Match, so a stale save gets a 412. */
  const versionAtEditStart = useRef(cell.version);
  /** Enter/Escape handle everything themselves; the input's blur must not save again. */
  const handledByKeyboard = useRef(false);
  /** Escape returns focus to the cell's button once it is back in the DOM. */
  const returnFocusToButton = useRef(false);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);

  const wasEditing = useRef(false);
  useEffect(() => {
    const started = isEditing && !wasEditing.current;
    const ended = !isEditing && wasEditing.current;
    wasEditing.current = isEditing;
    if (started) {
      setDraft(scoreInputValue(cell.value));
      versionAtEditStart.current = cell.version;
      handledByKeyboard.current = false;
      returnFocusToButton.current = false;
      // The input just mounted: focus it and select its whole pre-filled text.
      const input = inputRef.current;
      input?.focus();
      input?.select();
    }
    if (ended) {
      if (returnFocusToButton.current) buttonRef.current?.focus();
      setDraft("");
      setError(null);
    }
  }, [isEditing, cell.value, cell.version]);

  function saveIfChanged(value: number | null) {
    if (value === cell.value) return;
    putScore.mutate(
      {
        measurableId: measurable.id,
        weekStart: cell.week_start,
        value,
        ifMatch: versionAtEditStart.current,
      },
      { onError: (mutationError) => reportSaveError(mutationError, value) },
    );
  }

  function reportSaveError(mutationError: unknown, attemptedValue: number | null) {
    const current = conflictCurrent<ScoreCellData>(mutationError);
    if (!current) {
      toast.error("Couldn't save the score", { description: errorMessage(mutationError) });
      return;
    }
    // A 412: the hook already cached the server's cell, so this one shows it.
    const serverText = current.value === null ? "empty" : formatScore(current.value);
    const mineText = attemptedValue === null ? "empty" : formatScore(attemptedValue);
    toast.warning(`Someone else changed this score to ${serverText}.`, {
      action: {
        label: `Use my ${mineText}`,
        onClick: () =>
          putScore.mutate(
            // Deliberately without If-Match: the offer was to save mine anyway.
            { measurableId: measurable.id, weekStart: cell.week_start, value: attemptedValue },
            {
              onError: (retryError) =>
                toast.error("Couldn't save the score", { description: errorMessage(retryError) }),
            },
          ),
      },
    });
  }

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Enter") {
      event.preventDefault();
      const parsed = parseScoreInput(draft);
      if (!parsed.ok) {
        setError(parsed.message); // the bubble explains what's wrong; Enter does nothing else
        return;
      }
      handledByKeyboard.current = true;
      saveIfChanged(parsed.value);
      onFinishEdit("next");
    } else if (event.key === "Escape") {
      event.preventDefault();
      handledByKeyboard.current = true;
      returnFocusToButton.current = true;
      onFinishEdit("none");
    }
  }

  function handleBlur() {
    if (handledByKeyboard.current) return;
    const parsed = parseScoreInput(draft);
    if (!parsed.ok) {
      toast.error("Score not saved", { description: parsed.message });
      onFinishEdit("none");
      return;
    }
    saveIfChanged(parsed.value);
    onFinishEdit("none");
  }

  function handleMakeIssue() {
    makeIssue.mutate(
      { measurableId: measurable.id, weekStart: cell.week_start },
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

  const isSaving = putScore.isPending && putScore.variables !== undefined;
  const shownValue = isSaving ? (putScore.variables?.value ?? null) : cell.value;

  const content = (
    <>
      <span className={cn("min-w-0 truncate", isSaving && "text-muted-foreground")}>
        {shownValue === null ? "–" : formatScore(shownValue)}
      </span>
      {isSaving ? (
        // In place of the status icon; the cell keeps its size, so nothing shifts.
        <LoaderCircleIcon
          className="size-3 shrink-0 animate-spin text-muted-foreground"
          aria-hidden="true"
        />
      ) : (
        // Writers get the status in the button's aria-label; observers get it here.
        <MeasurableStatusIcon status={cell.status} decorative={canWrite} />
      )}
    </>
  );

  const emptyTooltip =
    cell.value === null
      ? cell.status === "pending"
        ? "Pending: this week isn't over yet"
        : "No score: a closed week without a score is off track"
      : undefined;

  let display: ReactNode;
  if (isEditing && canWrite) {
    display = (
      <div className="relative">
        <input
          ref={inputRef}
          type="text"
          inputMode="decimal"
          autoComplete="off"
          value={draft}
          onChange={(event) => {
            setDraft(event.target.value);
            if (error) setError(null);
          }}
          onKeyDown={handleKeyDown}
          onBlur={handleBlur}
          aria-label={`${measurable.name}, week of ${formatWeek(cell.week_start)} score`}
          aria-invalid={error ? true : undefined}
          className={cn(
            "h-11 w-full bg-transparent pr-6 pl-2 text-right text-sm tabular-nums outline-none",
            error && "outline-2 -outline-offset-2 outline-destructive",
          )}
        />
        {error && (
          <p
            role="alert"
            className="absolute top-full left-1/2 z-10 mt-1 w-max max-w-56 -translate-x-1/2 rounded-md bg-foreground px-2 py-1 text-xs font-normal text-background"
          >
            {error}
          </p>
        )}
      </div>
    );
  } else if (canWrite) {
    const ariaLabel = `${measurable.name}, week of ${formatWeek(cell.week_start)}: ${
      cell.value === null ? "no score" : formatScore(cell.value)
    }, ${SCORE_STATUS_TEXT[cell.status]}. Edit score`;
    const button = (
      <button
        type="button"
        ref={buttonRef}
        onClick={onStartEdit}
        aria-label={ariaLabel}
        className={cn(CELL_BOX, "hover:bg-foreground/5 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring")}
      >
        {content}
      </button>
    );
    display = emptyTooltip ? (
      <Tooltip>
        <TooltipTrigger render={button} />
        <TooltipContent>{emptyTooltip}</TooltipContent>
      </Tooltip>
    ) : (
      button
    );
  } else {
    // Observers: plain text with the same look; no button, no input, no flag-plus.
    const span = <span className={cn(CELL_BOX, "cursor-default")}>{content}</span>;
    display = emptyTooltip ? (
      <Tooltip>
        <TooltipTrigger render={span} />
        <TooltipContent>{emptyTooltip}</TooltipContent>
      </Tooltip>
    ) : (
      span
    );
  }

  const openIssueId = cell.open_issue_id;
  const issueTitle = openIssueTitle ?? "Open Issue";

  return (
    <td
      data-change-key={`${measurable.id}:${cell.week_start}`}
      className={cn(
        "relative border-b border-border p-0",
        STATUS_TINT[cell.status],
        isLastClosedWeek && "border-x border-primary/20",
      )}
    >
      {display}
      {openIssueId && (
        <Tooltip>
          <TooltipTrigger
            aria-label={`Open Issue: ${issueTitle}`}
            onClick={() => revealElement(`issue-${openIssueId}`, "issues")}
            className={cn(CORNER_BUTTON, "text-primary hover:bg-foreground/10 hover:text-primary")}
          >
            <FlagIcon className="fill-current" aria-hidden="true" />
          </TooltipTrigger>
          <TooltipContent>Open Issue: {issueTitle}</TooltipContent>
        </Tooltip>
      )}
      {canWrite && !openIssueId && cell.status === "off_track" && (
        <Tooltip>
          <TooltipTrigger
            aria-label="Make it an Issue"
            disabled={makeIssue.isPending}
            onClick={handleMakeIssue}
            className={cn(
              CORNER_BUTTON,
              !isLastClosedWeek && "opacity-0 group-hover/row:opacity-100 focus-visible:opacity-100",
            )}
          >
            <span className="relative inline-flex" aria-hidden="true">
              <FlagIcon aria-hidden="true" />
              <PlusIcon className="absolute -right-1 -bottom-1 size-2.5" aria-hidden="true" />
            </span>
          </TooltipTrigger>
          <TooltipContent>Make it an Issue</TooltipContent>
        </Tooltip>
      )}
    </td>
  );
}
