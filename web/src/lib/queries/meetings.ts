import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { client } from "@/lib/api/client";
import { ApiError, unwrap, unwrapResponse } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { queryKeys } from "./keys";

export type MeetingState = components["schemas"]["MeetingState"];
export type MeetingSection = MeetingState["section"];
export type MeetingSummary = components["schemas"]["MeetingSummary"];

/**
 * Put a meeting state into the cache: under its own id, and as the team's active
 * meeting (or clear that once it has ended). Every source of meeting state goes
 * through here: command responses and the SSE `hello` / `meeting` events.
 *
 * A command's response and the SSE event about another command can arrive in
 * either order, so an older state (by `server_now`) never replaces a newer one.
 */
export function storeMeeting(queryClient: QueryClient, teamId: string, meeting: MeetingState) {
  const key = queryKeys.meeting(teamId, meeting.id);
  const cached = queryClient.getQueryData<MeetingState>(key);
  if (cached && isOlder(meeting, cached)) return;

  queryClient.setQueryData<MeetingState>(key, meeting);
  queryClient.setQueryData<MeetingState | null>(queryKeys.activeMeeting(teamId), (current) => {
    if (meeting.status === "active") return meeting;
    // Ended: clear it, unless the cache already moved on to another meeting.
    return current && current.id !== meeting.id ? current : null;
  });
}

function isOlder(meeting: MeetingState, than: MeetingState) {
  return Date.parse(meeting.server_now) < Date.parse(than.server_now);
}

/**
 * A fetched state can be older than one the SSE stream stored while the request was
 * in flight: the server answered the GET just before the facilitator advanced, but
 * the event got here first. Keep whichever is newer, so a refetch never moves a
 * browser back a section (or brings back a meeting that has ended).
 *
 * Keeping the cached state resets its `dataUpdatedAt` a little late, which holds
 * the timer back by at most this request's round trip, until the next state.
 */
export function newestMeeting(queryClient: QueryClient, teamId: string, fetched: MeetingState) {
  const cached = queryClient.getQueryData<MeetingState>(queryKeys.meeting(teamId, fetched.id));
  return cached && isOlder(fetched, cached) ? cached : fetched;
}

/** The team's running meeting, or null when none is (`GET …/meetings/active`). */
export function useActiveMeeting(teamId: string, options?: { enabled?: boolean }) {
  const queryClient = useQueryClient();
  return useQuery({
    queryKey: queryKeys.activeMeeting(teamId),
    queryFn: async () => {
      const { data } = await unwrapResponse(
        client.GET("/api/teams/{team_id}/meetings/active", {
          params: { path: { team_id: teamId } },
        }),
      );
      // The only success status is 200 and its body is `MeetingState | null`;
      // unwrapResponse's NonNullable hides that null, so widen it back here.
      const fetched = data as MeetingState | null;
      if (fetched === null) return null;
      const latest = newestMeeting(queryClient, teamId, fetched);
      return latest.status === "ended" ? null : latest;
    },
    enabled: options?.enabled ?? true,
  });
}

/**
 * One meeting, running or ended (`GET …/meetings/{id}`). The SSE stream keeps it
 * fresh; `dataUpdatedAt` is when this browser received it, which the section
 * timer needs (see `lib/meeting-clock.ts`).
 */
export function useMeeting(teamId: string, meetingId: string) {
  const queryClient = useQueryClient();
  return useQuery({
    queryKey: queryKeys.meeting(teamId, meetingId),
    queryFn: async () =>
      newestMeeting(
        queryClient,
        teamId,
        await unwrap(
          client.GET("/api/teams/{team_id}/meetings/{meeting_id}", {
            params: { path: { team_id: teamId, meeting_id: meetingId } },
          }),
        ),
      ),
  });
}

/** The frozen summary of an ended meeting (`GET …/meetings/{id}/summary`). It never changes. */
export function useMeetingSummary(teamId: string, meetingId: string, options?: { enabled?: boolean }) {
  return useQuery({
    queryKey: queryKeys.meetingSummary(teamId, meetingId),
    queryFn: () =>
      unwrap(
        client.GET("/api/teams/{team_id}/meetings/{meeting_id}/summary", {
          params: { path: { team_id: teamId, meeting_id: meetingId } },
        }),
      ),
    enabled: options?.enabled ?? true,
    staleTime: Infinity,
  });
}

/**
 * From a 409 on start: the id of the meeting that is already running
 * (`details.meeting_id`), so the caller can take the user there instead.
 */
export function runningMeetingId(error: unknown): string | undefined {
  if (!(error instanceof ApiError) || error.status !== 409) return undefined;
  const { details } = error;
  if (typeof details !== "object" || details === null || !("meeting_id" in details)) {
    return undefined;
  }
  return typeof details.meeting_id === "string" ? details.meeting_id : undefined;
}

/** Start a meeting; the caller becomes its facilitator and first attendee (`POST …/meetings`). */
export function useStartMeeting(teamId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: ["team", teamId, "startMeeting"],
    mutationFn: () =>
      unwrap(client.POST("/api/teams/{team_id}/meetings", { params: { path: { team_id: teamId } } })),
    onSuccess: (meeting) => storeMeeting(queryClient, teamId, meeting),
  });
}

export type MeetingCommandInput = { meetingId: string };

/** Join a running meeting; joining twice is harmless (`POST …/meetings/{id}/join`). */
export function useJoinMeeting(teamId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: ["team", teamId, "joinMeeting"],
    mutationFn: ({ meetingId }: MeetingCommandInput) =>
      unwrap(
        client.POST("/api/teams/{team_id}/meetings/{meeting_id}/join", {
          params: { path: { team_id: teamId, meeting_id: meetingId } },
        }),
      ),
    onSuccess: (meeting) => storeMeeting(queryClient, teamId, meeting),
  });
}

export type AdvanceMeetingInput = MeetingCommandInput & {
  /** The section on screen when the facilitator clicked; a double click then can't skip one. */
  fromSection: MeetingSection;
};

/** Move to the next section; facilitator only (`POST …/meetings/{id}/advance`). */
export function useAdvanceMeeting(teamId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: ["team", teamId, "advanceMeeting"],
    mutationFn: ({ meetingId, fromSection }: AdvanceMeetingInput) =>
      unwrap(
        client.POST("/api/teams/{team_id}/meetings/{meeting_id}/advance", {
          params: { path: { team_id: teamId, meeting_id: meetingId } },
          body: { from_section: fromSection },
        }),
      ),
    onSuccess: (meeting) => storeMeeting(queryClient, teamId, meeting),
  });
}

export type RateMeetingInput = MeetingCommandInput & { rating: number };

/** Rate the meeting 1–10 in Conclude; can be changed until it ends (`PUT …/meetings/{id}/rating`). */
export function useRateMeeting(teamId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: ["team", teamId, "rateMeeting"],
    mutationFn: ({ meetingId, rating }: RateMeetingInput) =>
      unwrap(
        client.PUT("/api/teams/{team_id}/meetings/{meeting_id}/rating", {
          params: { path: { team_id: teamId, meeting_id: meetingId } },
          body: { rating },
        }),
      ),
    onSuccess: (meeting) => storeMeeting(queryClient, teamId, meeting),
  });
}

/** End the meeting for everyone and freeze its summary; facilitator only (`POST …/end`). */
export function useEndMeeting(teamId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: ["team", teamId, "endMeeting"],
    mutationFn: ({ meetingId }: MeetingCommandInput) =>
      unwrap(
        client.POST("/api/teams/{team_id}/meetings/{meeting_id}/end", {
          params: { path: { team_id: teamId, meeting_id: meetingId } },
        }),
      ),
    onSuccess: (meeting) => storeMeeting(queryClient, teamId, meeting),
  });
}

/**
 * Opening a running meeting's page joins it: the first time for a late joiner,
 * and harmlessly again after a refresh. Tries once per meeting; the returned
 * mutation carries any error so the page can offer a retry.
 */
export function useJoinOnOpen(teamId: string, meeting: MeetingState | undefined, viewerId: string | undefined) {
  const join = useJoinMeeting(teamId);
  const { mutate } = join;
  const triedFor = useRef<string | null>(null);
  const meetingId = meeting?.id;
  const needsJoin =
    meeting?.status === "active" &&
    viewerId !== undefined &&
    !meeting.attendees.some((attendee) => attendee.id === viewerId);

  useEffect(() => {
    if (!needsJoin || meetingId === undefined || triedFor.current === meetingId) return;
    triedFor.current = meetingId;
    mutate({ meetingId });
  }, [needsJoin, meetingId, mutate]);

  return join;
}
