import { QueryClient } from "@tanstack/react-query";
import { describe, expect, it } from "vitest";
import { ApiError } from "@/lib/api/errors";
import { queryKeys } from "./keys";
import { newestMeeting, runningMeetingId, storeMeeting, type MeetingState } from "./meetings";

const TEAM = "team_lead";

function state(overrides: Partial<MeetingState> = {}): MeetingState {
  return {
    id: "mt3",
    team_id: TEAM,
    status: "active",
    facilitator: { id: "u2", name: "Blake Brooks" },
    started_at: "2026-11-11T15:00:00Z",
    ended_at: null,
    section: "scorecard",
    section_started_at: "2026-11-11T15:00:00Z",
    agenda: [],
    section_elapsed_seconds: 0,
    section_over_time: false,
    scorecard_week: "2026-11-02",
    attendees: [],
    ratings: [],
    average_rating: null,
    server_now: "2026-11-11T15:00:00Z",
    ...overrides,
  };
}

describe("storeMeeting", () => {
  it("stores the meeting under its id and as the active meeting", () => {
    const queryClient = new QueryClient();
    const meeting = state();
    storeMeeting(queryClient, TEAM, meeting);
    expect(queryClient.getQueryData(queryKeys.meeting(TEAM, "mt3"))).toBe(meeting);
    expect(queryClient.getQueryData(queryKeys.activeMeeting(TEAM))).toBe(meeting);
  });

  it("never replaces a newer state with an older one that arrives late", () => {
    const queryClient = new QueryClient();
    const newer = state({ section: "ids", server_now: "2026-11-11T15:05:00Z" });
    const older = state({ section: "scorecard", server_now: "2026-11-11T15:04:59Z" });
    storeMeeting(queryClient, TEAM, newer);
    storeMeeting(queryClient, TEAM, older);
    expect(queryClient.getQueryData<MeetingState>(queryKeys.meeting(TEAM, "mt3"))?.section).toBe("ids");
  });

  it("clears the active meeting once it has ended, but keeps the ended state by id", () => {
    const queryClient = new QueryClient();
    storeMeeting(queryClient, TEAM, state());
    const ended = state({ status: "ended", ended_at: "2026-11-11T16:00:00Z", server_now: "2026-11-11T16:00:00Z" });
    storeMeeting(queryClient, TEAM, ended);
    expect(queryClient.getQueryData(queryKeys.activeMeeting(TEAM))).toBeNull();
    expect(queryClient.getQueryData<MeetingState>(queryKeys.meeting(TEAM, "mt3"))?.status).toBe("ended");
  });
});

describe("newestMeeting", () => {
  it("keeps the state the stream stored while a slower fetch was in flight", () => {
    const queryClient = new QueryClient();
    const streamed = state({ section: "ids", server_now: "2026-11-11T15:05:01Z" });
    storeMeeting(queryClient, TEAM, streamed);
    const fetched = state({ section: "scorecard", server_now: "2026-11-11T15:05:00Z" });
    expect(newestMeeting(queryClient, TEAM, fetched)).toBe(streamed);
  });

  it("takes the fetched state when it is newer, or when nothing is cached", () => {
    const queryClient = new QueryClient();
    const fetched = state({ section: "ids", server_now: "2026-11-11T15:05:01Z" });
    expect(newestMeeting(queryClient, TEAM, fetched)).toBe(fetched);
    storeMeeting(queryClient, TEAM, state());
    expect(newestMeeting(queryClient, TEAM, fetched)).toBe(fetched);
  });
});

describe("runningMeetingId", () => {
  it("reads the running meeting's id from a 409 on start", () => {
    const error = new ApiError(409, "conflict", "A meeting is already running", { meeting_id: "mt7" });
    expect(runningMeetingId(error)).toBe("mt7");
  });

  it("is undefined for anything else", () => {
    expect(runningMeetingId(new ApiError(403, "forbidden", "No"))).toBeUndefined();
    expect(runningMeetingId(new ApiError(409, "conflict", "Other", { other: 1 }))).toBeUndefined();
    expect(runningMeetingId(new Error("boom"))).toBeUndefined();
  });
});
