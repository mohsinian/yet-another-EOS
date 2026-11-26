"use client";

import type { components } from "@/lib/api/schema";

type TeamDetail = components["schemas"]["TeamDetail"];

export type MeetingSummaryViewProps = {
  team: TeamDetail;
  meetingId: string;
};

/** STUB (spec 4c replaces it): the frozen summary of an ended meeting. */
export function MeetingSummaryView({ meetingId }: MeetingSummaryViewProps) {
  return <p className="text-sm text-muted-foreground">Meeting {meetingId} has ended.</p>;
}
