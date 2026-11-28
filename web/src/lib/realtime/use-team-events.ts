import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { z } from "zod";
import { queryKeys, type TeamResource } from "@/lib/queries/keys";
import { storeMeeting, type MeetingState } from "@/lib/queries/meetings";
import { refreshActivity } from "@/lib/queries/audit";

/** How the stream to `GET /api/teams/{team_id}/events` is doing. */
export type ConnectionStatus = "connecting" | "live" | "reconnecting";

/** The resource names the API can ask us to refetch (`services/events.py`). */
const TEAM_RESOURCES: readonly TeamResource[] = ["scorecard", "issues", "todos", "rocks"];

const FIRST_RECONNECT_SECONDS = 2;
const MAX_RECONNECT_SECONDS = 30;

/**
 * Loose message shapes: they check only the fields this hook reads and pass the
 * rest through untouched, because the API sends whole `MeetingState`s and the
 * query cache wants them whole.
 */
const meetingStateSchema = z.object({ id: z.string(), status: z.enum(["active", "ended"]) }).loose();
const helloSchema = z.object({ server_now: z.string(), meeting: meetingStateSchema.nullable() });
const invalidateSchema = z.object({ resources: z.array(z.string()) });
const meetingSchema = z.object({ meeting: meetingStateSchema });
const resyncSchema = z.looseObject({});

/** Parse one SSE `data` payload; undefined (with a warning) for anything malformed. */
function parseMessage<T>(schema: z.ZodType<T>, raw: string): T | undefined {
  let json: unknown;
  try {
    json = JSON.parse(raw);
  } catch {
    console.warn("Ignoring a team event whose data is not JSON");
    return undefined;
  }
  const parsed = schema.safeParse(json);
  if (!parsed.success) {
    console.warn("Ignoring a malformed team event:", parsed.error.message);
    return undefined;
  }
  return parsed.data;
}

/**
 * The team's Server-Sent Events stream: keeps the team's queries fresh while the
 * page is open and reports whether the connection is up. One `EventSource` per
 * mounted hook. Returns `"connecting"` (and opens nothing) when `enabled` is false.
 */
export function useTeamEvents(teamId: string, options?: { enabled?: boolean }): ConnectionStatus {
  const enabled = options?.enabled ?? true;
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<ConnectionStatus>("connecting");

  useEffect(() => {
    if (!enabled) return;

    let disposed = false;
    let attempts = 0; // how many manual reconnects in a row (reset by the next hello)
    let timer: ReturnType<typeof setTimeout> | undefined;
    let source: EventSource | null = null;

    // Only for CLOSED errors; when readyState is CONNECTING the browser retries itself.
    const scheduleReconnect = () => {
      const seconds = Math.min(FIRST_RECONNECT_SECONDS * 2 ** attempts, MAX_RECONNECT_SECONDS);
      attempts += 1;
      timer = setTimeout(() => {
        if (!disposed) connect();
      }, seconds * 1000);
    };

    const connect = () => {
      setStatus("connecting");
      source = new EventSource(`/api/teams/${encodeURIComponent(teamId)}/events`);

      // First connect and every reconnect: the server's clock and meeting, then
      // a refetch of everything of this team, which closes the gap between the
      // page's first fetch and this subscription.
      source.addEventListener("hello", (event) => {
        const message = parseMessage(helloSchema, event.data);
        if (!message) return;
        attempts = 0; // the stream is healthy again: back off from scratch next time
        setStatus("live");
        // The loose schema kept every field; the cache expects the full state.
        if (message.meeting) {
          storeMeeting(queryClient, teamId, message.meeting as MeetingState);
        } else {
          queryClient.setQueryData<MeetingState | null>(queryKeys.activeMeeting(teamId), null);
        }
        void queryClient.invalidateQueries({ queryKey: queryKeys.team(teamId) });
      });

      source.addEventListener("invalidate", (event) => {
        const message = parseMessage(invalidateSchema, event.data);
        if (!message) return;
        for (const name of message.resources) {
          // Ignore unknown names: the API may outgrow this build.
          const resource = TEAM_RESOURCES.find((candidate) => candidate === name);
          if (!resource) continue;
          void queryClient.invalidateQueries({ queryKey: queryKeys.resource(teamId, resource) });
        }
        // Every recorded change is also an audit event (no-op unless an Activity page is open).
        void refreshActivity(queryClient, teamId).catch(() => undefined);
      });

      source.addEventListener("meeting", (event) => {
        const message = parseMessage(meetingSchema, event.data);
        if (!message) return;
        storeMeeting(queryClient, teamId, message.meeting as MeetingState);
        // Meeting changes are recorded too (started, joined, advanced, rated, ended).
        // A failed refresh is harmless: the next change or a reload catches up.
        void refreshActivity(queryClient, teamId).catch(() => undefined);
      });

      source.addEventListener("resync", (event) => {
        if (!parseMessage(resyncSchema, event.data)) return;
        // The API lost events (its broker disconnected): refetch everything.
        void queryClient.invalidateQueries({ queryKey: queryKeys.team(teamId) });
      });

      source.onerror = () => {
        setStatus("reconnecting");
        if (source?.readyState === EventSource.CONNECTING) return; // the browser is on it
        // CLOSED: the server refused the stream (restarting, 401/403, 502, ...).
        // Refetching `me` turns a dead session into a /login redirect via the
        // existing global handler; a lost permission shows on the page.
        void queryClient.invalidateQueries({ queryKey: queryKeys.me });
        void queryClient.invalidateQueries({ queryKey: queryKeys.teamDetail(teamId) });
        source?.close();
        scheduleReconnect();
      };
    };

    connect();

    return () => {
      disposed = true;
      if (timer !== undefined) clearTimeout(timer);
      source?.close();
    };
  }, [teamId, enabled, queryClient]);

  return enabled ? status : "connecting";
}
