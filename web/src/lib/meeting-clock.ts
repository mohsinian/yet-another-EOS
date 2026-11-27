import { useEffect, useState } from "react";
import type { MeetingState } from "@/lib/queries/meetings";

/** The last minute of a section shows as "ending" (amber) before it goes over (red). */
export const ENDING_SECONDS = 60;

export type SectionClock = {
  /** Whole seconds since the current section started. Never negative. */
  elapsedSeconds: number;
  /** The section's planned length from the agenda. */
  plannedSeconds: number;
  /** Seconds left; 0 once the section is over time. */
  remainingSeconds: number;
  /** Seconds past the planned length; 0 until then. */
  overSeconds: number;
  /** normal → ending (last minute) → over. Same rule as the API: over when elapsed > planned. */
  tone: "normal" | "ending" | "over";
};

type ClockInput = Pick<
  MeetingState,
  "status" | "section" | "agenda" | "section_started_at" | "section_elapsed_seconds" | "server_now"
>;

/**
 * Where the section timer stands at `nowMs` (this browser's clock).
 *
 * The server owns the timer: it sends when the section started and its own
 * `server_now`. This browser's clock may be minutes off, so it is never compared
 * with server times directly. Instead the server's clock is estimated as
 * `server_now + (time passed here since the state arrived)`, which only needs this
 * browser's clock to tick at the right speed. Every browser that got the same
 * state therefore shows the same time, give or take network latency.
 *
 * An ended meeting's timer is frozen at the server's `section_elapsed_seconds`.
 */
export function sectionClock(meeting: ClockInput, receivedAtMs: number, nowMs: number): SectionClock {
  const plannedSeconds =
    meeting.agenda.find((item) => item.key === meeting.section)?.planned_seconds ?? 0;

  let elapsedSeconds: number;
  if (meeting.status === "ended") {
    elapsedSeconds = meeting.section_elapsed_seconds;
  } else {
    const serverNowMs = Date.parse(meeting.server_now) + Math.max(0, nowMs - receivedAtMs);
    const elapsedMs = serverNowMs - Date.parse(meeting.section_started_at);
    elapsedSeconds = Math.max(0, Math.floor(elapsedMs / 1000));
  }

  const overSeconds = Math.max(0, elapsedSeconds - plannedSeconds);
  const remainingSeconds = Math.max(0, plannedSeconds - elapsedSeconds);
  const tone =
    elapsedSeconds > plannedSeconds ? "over" : remainingSeconds <= ENDING_SECONDS ? "ending" : "normal";
  return { elapsedSeconds, plannedSeconds, remainingSeconds, overSeconds, tone };
}

/** 75 → "1:15", 3600 → "1:00:00". Whole seconds, no sign. */
export function formatClock(totalSeconds: number): string {
  const seconds = Math.max(0, Math.floor(totalSeconds));
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = seconds % 60;
  const ss = String(s).padStart(2, "0");
  return h > 0 ? `${h}:${String(m).padStart(2, "0")}:${ss}` : `${m}:${ss}`;
}

/** 300 → "5 min", 3600 → "60 min": agenda lengths. */
export function formatMinutes(totalSeconds: number): string {
  return `${Math.round(totalSeconds / 60)} min`;
}

/**
 * The section timer, re-rendering about four times a second while the meeting
 * runs (so the displayed second never lags by more than a quarter second).
 * Use it only in the small component that shows the time.
 *
 * @param receivedAtMs when this browser received `meeting`: the query's `dataUpdatedAt`.
 */
export function useSectionClock(meeting: ClockInput, receivedAtMs: number): SectionClock {
  const running = meeting.status === "active";
  const [nowMs, setNowMs] = useState(() => Date.now());

  useEffect(() => {
    if (!running) return;
    const id = setInterval(() => setNowMs(Date.now()), 250);
    return () => clearInterval(id);
  }, [running]);

  // A state that arrived after the last tick is newer than nowMs; read the clock again.
  return sectionClock(meeting, receivedAtMs, Math.max(nowMs, receivedAtMs));
}
