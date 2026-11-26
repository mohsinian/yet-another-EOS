"use client";

import { useMemo, useRef } from "react";
import { useChangeHighlight } from "@/lib/change-highlight";
import { initials, roleLabel } from "@/lib/format";
import type { MeetingState } from "@/lib/queries/meetings";
import { Avatar, AvatarFallback, AvatarGroup, AvatarGroupCount } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

type Attendee = MeetingState["attendees"][number];

type AttendeeListProps = {
  attendees: Attendee[];
  /** The signed-in user's id, for the "(you)" marker. */
  viewerId: string;
  /** The facilitator's id, for their badge. */
  facilitatorId: string;
};

function attendeeBadge(attendee: Attendee, facilitatorId: string) {
  if (attendee.id === facilitatorId) return { label: "Facilitator", variant: "default" as const };
  return {
    label: roleLabel(attendee.role),
    variant: attendee.role === "observer" ? ("outline" as const) : ("secondary" as const),
  };
}

/**
 * Who is in the room, in join order. The full list at ≥ lg; a compact avatar group
 * with the names in a tooltip below that. New attendees flash (key = user id).
 */
export function AttendeeList({ attendees, viewerId, facilitatorId }: AttendeeListProps) {
  const listRef = useRef<HTMLUListElement>(null);
  const signatures = useMemo(() => new Map(attendees.map((a) => [a.id, a.id])), [attendees]);
  useChangeHighlight(listRef, signatures);

  const names = useMemo(() => attendees.map((a) => a.name).join(", "), [attendees]);

  return (
    <>
      {/*
        Both forms render at once; exactly one is visible at any width (the hidden one
        is `display: none`, so screen readers hear the list only once).
      */}
      <div className="hidden lg:block">
        <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
          Attendees · {attendees.length}
        </p>
        <ul ref={listRef} aria-label="Attendees" className="mt-2 divide-y">
          {attendees.map((attendee) => {
            const badge = attendeeBadge(attendee, facilitatorId);
            return (
              <li key={attendee.id} data-change-key={attendee.id} className="flex items-center gap-2 py-1.5">
                <Avatar size="sm">
                  <AvatarFallback>{initials(attendee.name)}</AvatarFallback>
                </Avatar>
                <span className="min-w-0 flex-1 truncate text-sm">
                  {attendee.name}
                  {attendee.id === viewerId && " (you)"}
                </span>
                <Badge variant={badge.variant}>{badge.label}</Badge>
              </li>
            );
          })}
        </ul>
      </div>

      <div className="lg:hidden">
        <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
          Attendees · {attendees.length}
        </p>
        <Tooltip>
          <TooltipTrigger
            render={<div aria-label={`Attendees: ${names}`} className="flex justify-start pt-2" />}
          >
            <AvatarGroup>
              {attendees.slice(0, 6).map((attendee) => (
                <Avatar key={attendee.id} size="sm">
                  <AvatarFallback>{initials(attendee.name)}</AvatarFallback>
                </Avatar>
              ))}
              {attendees.length > 6 && <AvatarGroupCount>+{attendees.length - 6}</AvatarGroupCount>}
            </AvatarGroup>
          </TooltipTrigger>
          <TooltipContent>{names}</TooltipContent>
        </Tooltip>
      </div>
    </>
  );
}
