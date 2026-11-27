import { describe, expect, it } from "vitest";
import { formatClock, formatMinutes, sectionClock } from "./meeting-clock";

const AGENDA = [
  { key: "scorecard" as const, title: "Scorecard", planned_seconds: 300 },
  { key: "ids" as const, title: "IDS", planned_seconds: 3600 },
  { key: "conclude" as const, title: "Conclude", planned_seconds: 600 },
];

/** A Scorecard section that started at 15:00:00Z; the server built the state at `serverNow`. */
function meeting(serverNow: string, overrides: Partial<Parameters<typeof sectionClock>[0]> = {}) {
  return {
    status: "active" as const,
    section: "scorecard" as const,
    agenda: AGENDA,
    section_started_at: "2026-11-11T15:00:00Z",
    section_elapsed_seconds: 0,
    server_now: serverNow,
    ...overrides,
  };
}

describe("sectionClock", () => {
  it("counts from the server's clock, not this browser's", () => {
    // This browser's clock is a whole day and a bit off; only the time passed here counts.
    const receivedAt = Date.parse("2026-11-12T09:30:00Z");
    const clock = sectionClock(meeting("2026-11-11T15:01:00Z"), receivedAt, receivedAt + 15_000);
    expect(clock.elapsedSeconds).toBe(75);
    expect(clock.remainingSeconds).toBe(225);
    expect(clock.tone).toBe("normal");
  });

  it("shows the last minute as ending, and exactly the planned length as not over", () => {
    const at = (serverNow: string) => sectionClock(meeting(serverNow), 0, 0);
    expect(at("2026-11-11T15:03:59Z").tone).toBe("normal"); // 61 s left
    expect(at("2026-11-11T15:04:00Z").tone).toBe("ending"); // 60 s left
    const atLimit = at("2026-11-11T15:05:00Z");
    expect(atLimit).toMatchObject({ elapsedSeconds: 300, remainingSeconds: 0, overSeconds: 0, tone: "ending" });
  });

  it("goes over time one second past the plan and keeps counting", () => {
    const clock = sectionClock(meeting("2026-11-11T15:07:13Z"), 0, 0);
    expect(clock).toMatchObject({ elapsedSeconds: 433, remainingSeconds: 0, overSeconds: 133, tone: "over" });
  });

  it("uses the planned length of the current section", () => {
    const clock = sectionClock(meeting("2026-11-11T15:10:00Z", { section: "ids" }), 0, 0);
    expect(clock).toMatchObject({ plannedSeconds: 3600, remainingSeconds: 3000, tone: "normal" });
  });

  it("freezes an ended meeting at the server's elapsed time", () => {
    const ended = meeting("2026-11-11T16:00:00Z", { status: "ended", section_elapsed_seconds: 42 });
    expect(sectionClock(ended, 0, 10_000_000).elapsedSeconds).toBe(42);
  });

  it("never goes negative, even if this browser's clock steps backwards", () => {
    const early = meeting("2026-11-11T14:59:58Z");
    expect(sectionClock(early, 5_000, 1_000).elapsedSeconds).toBe(0);
  });
});

describe("formatClock", () => {
  it.each([
    [0, "0:00"],
    [9, "0:09"],
    [75, "1:15"],
    [3599, "59:59"],
    [3600, "1:00:00"],
    [3725, "1:02:05"],
  ])("%i s → %s", (seconds, text) => {
    expect(formatClock(seconds)).toBe(text);
  });
});

describe("formatMinutes", () => {
  it("rounds agenda lengths to whole minutes", () => {
    expect(formatMinutes(300)).toBe("5 min");
    expect(formatMinutes(3600)).toBe("60 min");
  });
});
