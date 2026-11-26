"use client";

import type { components } from "@/lib/api/schema";
import type { MeetingState } from "@/lib/queries/meetings";

type TeamDetail = components["schemas"]["TeamDetail"];

export type MeetingRoomProps = {
  /** The team (viewer rights, members, company time zone). */
  team: TeamDetail;
  /** The running meeting (status "active"). */
  meeting: MeetingState;
  /** When this browser received `meeting` (the query's `dataUpdatedAt`); feeds the timer. */
  receivedAt: number;
  /** True while this browser's automatic join is in flight. */
  isJoining: boolean;
  /** Set when the automatic join failed. */
  joinError: Error | null;
  onRetryJoin: () => void;
};

/** STUB (spec 4b replaces it): the live meeting. */
export function MeetingRoom({ meeting }: MeetingRoomProps) {
  return <p className="text-sm text-muted-foreground">Meeting {meeting.id} is running.</p>;
}
