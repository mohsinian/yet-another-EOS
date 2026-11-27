"use client";

import { useEffect, useRef, useState } from "react";
import { formatClock, useSectionClock } from "@/lib/meeting-clock";
import type { MeetingState } from "@/lib/queries/meetings";
import { cn } from "cn";

type SectionTimerProps = {
  /** The running meeting; the clock reads its agenda and section start. */
  meeting: MeetingState;
  /** When this browser received `meeting` (the query's `dataUpdatedAt`). */
  receivedAt: number;
};

/** Text and tint per tone; the words ("left" / "over time") always carry the state with the colour. */
const TONES = {
  normal: { text: "text-foreground", tint: "", bar: "bg-status-on-track-foreground" },
  ending: {
    text: "text-status-ending-foreground",
    tint: "bg-status-ending",
    bar: "bg-status-ending-foreground",
  },
  over: {
    text: "text-status-off-track-foreground",
    tint: "bg-status-off-track",
    bar: "bg-status-off-track-foreground",
  },
} as const;

/**
 * The section timer: the most important thing on the page. Ticks about four times a
 * second (via `useSectionClock`), so it lives in this small component and nowhere else.
 *
 * Screen readers don't hear the ticking: the timer's accessible label is rounded to
 * whole minutes, and a separate polite live region says only two things, once each —
 * that the section went over time, and which section the meeting moved into.
 */
export function SectionTimer({ meeting, receivedAt }: SectionTimerProps) {
  const clock = useSectionClock(meeting, receivedAt);
  const title = meeting.agenda.find((item) => item.key === meeting.section)?.title ?? meeting.section;
  const over = clock.tone === "over";

  const [announcement, setAnnouncement] = useState("");
  const previousTone = useRef(clock.tone);
  const previousSection = useRef(meeting.section);

  useEffect(() => {
    if (meeting.section !== previousSection.current) {
      setAnnouncement(`Now in ${title}`);
    } else if (over && previousTone.current !== "over") {
      setAnnouncement(`${title} is over time`);
    }
    previousSection.current = meeting.section;
    previousTone.current = clock.tone;
  }, [clock.tone, meeting.section, over, title]);

  const tone = TONES[clock.tone];
  // The section's progress: full once over time, 0 when the agenda gives no length.
  const fraction = clock.plannedSeconds > 0 ? Math.min(clock.elapsedSeconds / clock.plannedSeconds, 1) : 0;
  const label = `${title} timer, ${spokenMinutes(over ? clock.overSeconds : clock.remainingSeconds)} ${
    over ? "over" : "left"
  }`;

  return (
    <div>
      <div role="timer" aria-live="off" aria-label={label} className={cn("rounded-lg px-3 py-3", tone.tint)}>
        <p className={cn("text-5xl font-semibold tabular-nums tracking-tight", tone.text)}>
          {over ? `+${formatClock(clock.overSeconds)}` : formatClock(clock.remainingSeconds)}
        </p>
        <p className={cn("mt-0.5 text-xs font-medium", tone.text)}>
          {over ? "over time" : `left of ${formatClock(clock.plannedSeconds)}`}
        </p>
        <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-muted">
          <div
            className={cn(
              "h-full rounded-full transition-[width] duration-1000 ease-linear motion-reduce:transition-none",
              tone.bar,
            )}
            style={{ width: `${fraction * 100}%` }}
          />
        </div>
      </div>
      <p aria-live="polite" className="sr-only">
        {announcement}
      </p>
    </div>
  );
}

/** Whole minutes for the timer's label, so it doesn't change every second: "3 minutes", "1 minute", "less than a minute". */
function spokenMinutes(seconds: number): string {
  if (seconds < 60) return "less than a minute";
  const minutes = Math.round(seconds / 60);
  return `${minutes} ${minutes === 1 ? "minute" : "minutes"}`;
}
