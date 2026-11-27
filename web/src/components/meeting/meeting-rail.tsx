"use client";

import { ArrowRightIcon, CheckIcon, CircleStopIcon, LoaderCircleIcon, MicIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { AttendeeList } from "@/components/meeting/attendee-list";
import { EndMeetingDialog } from "@/components/meeting/end-meeting-dialog";
import { SectionTimer } from "@/components/meeting/section-timer";
import { Button } from "@/components/ui/button";
import { ApiError, errorMessage } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { formatTime } from "@/lib/format";
import { formatMinutes } from "@/lib/meeting-clock";
import { useAdvanceMeeting, type MeetingState } from "@/lib/queries/meetings";
import { cn } from "cn";

type TeamDetail = components["schemas"]["TeamDetail"];

type MeetingRailProps = {
  team: TeamDetail;
  meeting: MeetingState;
  /** When this browser received `meeting`; feeds the section timer. */
  receivedAt: number;
};

/**
 * The meeting rail: title, agenda with the server-owned timer, the one primary
 * action, the attendees, and "End meeting" early. Sticky beside the section at ≥ lg;
 * stacked compactly above it below that.
 */
export function MeetingRail({ team, meeting, receivedAt }: MeetingRailProps) {
  const isFacilitator = meeting.facilitator.id === team.viewer.id;
  // An admin can end someone else's meeting too (say its facilitator has left), never advance it.
  const isAdmin = team.viewer.role === "admin";
  const isConclude = meeting.section === "conclude";
  const advance = useAdvanceMeeting(team.id);
  const [endDialogOpen, setEndDialogOpen] = useState(false);

  const sectionIndex = meeting.agenda.findIndex((item) => item.key === meeting.section);
  const next = meeting.agenda[sectionIndex + 1];

  function handleAdvance() {
    if (!next) return;
    advance.mutate(
      { meetingId: meeting.id, fromSection: meeting.section },
      {
        onError: (error) => {
          // Someone already advanced this section; the newer state is on its way.
          if (error instanceof ApiError && error.status === 409) return;
          toast.error("Couldn't move to the next section", { description: errorMessage(error) });
        },
      },
    );
  }

  return (
    <div className="flex flex-col gap-4 rounded-xl border bg-card p-4 lg:sticky lg:top-20 lg:self-start">
      <div>
        <h1 className="text-lg font-semibold">Level 10 Meeting</h1>
        <p className="mt-0.5 text-xs text-muted-foreground">
          {team.name} · started {formatTime(meeting.started_at, team.context.timezone)}
        </p>
      </div>

      {/*
        The agenda renders twice (vertical with the timer at ≥ lg, a 3-step row below);
        exactly one is visible at any width.
      */}
      <ol aria-label="Agenda" className="hidden flex-col gap-1 lg:flex">
        {meeting.agenda.map((item, index) => {
          const isCurrent = index === sectionIndex;
          const isDone = index < sectionIndex;
          return (
            <li key={item.key} aria-current={isCurrent ? "step" : undefined}>
              <div
                className={cn(
                  "flex items-center gap-2 rounded-lg px-2 py-1.5",
                  isCurrent && "bg-muted",
                  isDone && "text-muted-foreground",
                )}
              >
                <span
                  aria-hidden="true"
                  className={cn(
                    "flex size-5 shrink-0 items-center justify-center rounded-full text-xs font-semibold tabular-nums",
                    isDone ? "" : isCurrent ? "bg-background" : "bg-muted",
                  )}
                >
                  {isDone ? <CheckIcon className="size-3.5" /> : index + 1}
                </span>
                <span className={cn("min-w-0 flex-1 truncate text-sm", isCurrent && "font-medium")}>
                  {item.title}
                </span>
                <span className="text-xs text-muted-foreground tabular-nums">
                  {formatMinutes(item.planned_seconds)}
                </span>
              </div>
              {isCurrent && (
                <div className="mt-1.5">
                  <SectionTimer meeting={meeting} receivedAt={receivedAt} />
                </div>
              )}
            </li>
          );
        })}
      </ol>

      <ol aria-label="Agenda" className="grid grid-cols-3 gap-2 lg:hidden">
        {meeting.agenda.map((item, index) => {
          const isCurrent = index === sectionIndex;
          const isDone = index < sectionIndex;
          return (
            <li
              key={item.key}
              aria-current={isCurrent ? "step" : undefined}
              className={cn(
                "flex min-w-0 items-center gap-1.5 rounded-md px-2 py-1.5 text-xs",
                isCurrent && "bg-muted font-medium",
                isDone && "text-muted-foreground",
              )}
            >
              <span aria-hidden="true" className="flex size-4 shrink-0 items-center justify-center">
                {isDone ? <CheckIcon className="size-3" /> : index + 1}
              </span>
              <span className="truncate">{item.title}</span>
            </li>
          );
        })}
      </ol>

      <div className="lg:hidden">
        <SectionTimer meeting={meeting} receivedAt={receivedAt} />
      </div>

      {/* The one primary action at a time. */}
      {isFacilitator ? (
        isConclude ? (
          <Button size="lg" className="w-full" onClick={() => setEndDialogOpen(true)}>
            End meeting
          </Button>
        ) : (
          <Button size="lg" className="w-full" onClick={handleAdvance} disabled={advance.isPending}>
            {advance.isPending && <LoaderCircleIcon className="animate-spin" aria-hidden="true" />}
            Next: {next?.title}
            {!advance.isPending && <ArrowRightIcon aria-hidden="true" />}
          </Button>
        )
      ) : (
        <div>
          <p className="flex items-center gap-1.5 text-sm text-muted-foreground">
            <MicIcon className="size-4" aria-hidden="true" />
            Facilitated by {meeting.facilitator.name}
          </p>
          <p className="mt-0.5 text-xs text-muted-foreground">
            {isAdmin
              ? "Only the facilitator can move the meeting on. As an admin, you can end it."
              : "Only the facilitator can move the meeting on."}
          </p>
        </div>
      )}

      <AttendeeList
        attendees={meeting.attendees}
        viewerId={team.viewer.id}
        facilitatorId={meeting.facilitator.id}
      />

      {/* Ending early; the facilitator's primary button already ends it in Conclude. */}
      {(isFacilitator ? !isConclude : isAdmin) && (
        <Button
          variant="ghost"
          size="sm"
          className="self-start text-muted-foreground"
          onClick={() => setEndDialogOpen(true)}
        >
          <CircleStopIcon aria-hidden="true" />
          End meeting
        </Button>
      )}

      <EndMeetingDialog
        team={team}
        meeting={meeting}
        open={endDialogOpen}
        onOpenChange={setEndDialogOpen}
      />
    </div>
  );
}
