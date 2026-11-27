"use client";

import { ArrowRightIcon, LoaderCircleIcon, PlayIcon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { Button, buttonVariants } from "@/components/ui/button";
import { errorMessage } from "@/lib/api/errors";
import { formatClock, useSectionClock } from "@/lib/meeting-clock";
import {
  runningMeetingId,
  useActiveMeeting,
  useStartMeeting,
  type MeetingState,
} from "@/lib/queries/meetings";
import { useTeam } from "@/lib/queries/team";
import { meetingPath } from "@/lib/routes";
import { cn } from "cn";

/**
 * The Team page title row's right side: "Start meeting" for writers when nothing
 * is running, and a compact "Meeting in progress" box (ticking timer, Join/Open
 * link) while one is. Observers see the box too, but never the button. Loading
 * and errors render nothing: the title row must not jump, and the next SSE
 * `hello` refetches the query anyway.
 */
export function MeetingBanner({ teamId }: { teamId: string }) {
  const team = useTeam(teamId);
  const activeMeeting = useActiveMeeting(teamId);
  const start = useStartMeeting(teamId);
  const router = useRouter();

  const meeting = activeMeeting.data;
  const viewer = team.data?.viewer;

  function handleStart() {
    start.mutate(undefined, {
      onSuccess: (started) => router.push(meetingPath(teamId, started.id)),
      onError: (error) => {
        // A teammate started one first: the 409 names that meeting, so take the
        // user there instead of showing a failure.
        const runningId = runningMeetingId(error);
        if (runningId) {
          toast.info("A meeting is already running", { description: "Taking you there." });
          router.push(meetingPath(teamId, runningId));
        } else {
          toast.error("Couldn't start the meeting", { description: errorMessage(error) });
        }
      },
    });
  }

  if (activeMeeting.isPending || activeMeeting.isError) return null;

  if (!meeting) {
    if (!viewer?.can_write) return null;
    return (
      <Button onClick={handleStart} disabled={start.isPending}>
        {start.isPending ? (
          <LoaderCircleIcon className="animate-spin" aria-hidden="true" />
        ) : (
          <PlayIcon aria-hidden="true" />
        )}
        Start meeting
      </Button>
    );
  }

  const sectionTitle =
    meeting.agenda.find((item) => item.key === meeting.section)?.title ?? meeting.section;
  const isAttending = viewer !== undefined && meeting.attendees.some((a) => a.id === viewer.id);

  return (
    <div
      role="status"
      aria-label="Meeting in progress"
      className="flex items-center gap-3 rounded-lg border bg-card px-3 py-2"
    >
      <span
        aria-hidden="true"
        className="size-2 shrink-0 rounded-full bg-status-on-track-foreground motion-safe:animate-pulse"
      />
      <div className="min-w-0">
        <p className="text-sm font-medium">
          {/* The ticking time never reaches screen readers: the static line gives
              the section instead, so nothing in here changes every second. */}
          <span aria-hidden="true">Meeting in progress · {sectionTitle} · </span>
          <span className="sr-only">Meeting in progress · {sectionTitle}</span>
          <BannerTimer meeting={meeting} receivedAt={activeMeeting.dataUpdatedAt} />
        </p>
        <p className="truncate text-xs text-muted-foreground">
          Facilitated by {meeting.facilitator.name}
        </p>
      </div>
      <Link
        href={meetingPath(teamId, meeting.id)}
        className={cn(buttonVariants({ size: "sm" }), "shrink-0")}
      >
        {isAttending ? "Open meeting" : "Join meeting"}
        <ArrowRightIcon aria-hidden="true" />
      </Link>
    </div>
  );
}

/**
 * The box's ticking clock, in its own tiny component so the ~4×/s re-render
 * stops here: the rest of the title row only re-renders when the meeting state
 * itself changes. Hidden from screen readers (see above); over time shows in
 * the red status colour together with the word "over", never colour alone.
 */
function BannerTimer({ meeting, receivedAt }: { meeting: MeetingState; receivedAt: number }) {
  const clock = useSectionClock(meeting, receivedAt);
  const over = clock.tone === "over";
  return (
    <span
      aria-hidden="true"
      className={cn("tabular-nums", over && "text-status-off-track-foreground")}
    >
      {formatClock(over ? clock.overSeconds : clock.remainingSeconds)} {over ? "over" : "left"}
    </span>
  );
}
