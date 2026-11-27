"use client";

import { CircleAlertIcon, EyeIcon } from "lucide-react";
import { useEffect, useRef } from "react";
import { Alert, AlertAction, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { IssuesSection } from "@/components/team/issues-section";
import { ScorecardSection } from "@/components/team/scorecard-section";
import { SectionHeadingLevel } from "@/components/team/section-card";
import type { components } from "@/lib/api/schema";
import { errorMessage } from "@/lib/api/errors";
import { formatWeek } from "@/lib/format";
import type { MeetingState } from "@/lib/queries/meetings";
import { MeetingRail } from "./meeting-rail";
import { RatingCard } from "./rating-card";
import { ThisMeetingCard } from "./this-meeting-card";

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

/**
 * The live meeting: the rail (agenda, timer, the one primary action, attendees)
 * beside the current section. The section title comes from the agenda; switching
 * sections scrolls to the top and moves focus to the section heading.
 */
export function MeetingRoom({ team, meeting, receivedAt, joinError, onRetryJoin }: MeetingRoomProps) {
  const isObserver = team.viewer.role === "observer";

  const sectionIndex = meeting.agenda.findIndex((item) => item.key === meeting.section);
  const sectionTitle = meeting.agenda[sectionIndex]?.title ?? meeting.section;

  const sectionHeadingRef = useRef<HTMLHeadingElement>(null);
  const isFirstRender = useRef(true);

  // A section change lands everyone in the new section: window to the top, focus on
  // the heading, so keyboard and screen-reader users arrive with it.
  useEffect(() => {
    if (isFirstRender.current) {
      isFirstRender.current = false;
      return;
    }
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.scrollTo({ top: 0, behavior: reduceMotion ? "auto" : "smooth" });
    sectionHeadingRef.current?.focus();
  }, [meeting.section]);

  return (
    <div className="grid gap-5 lg:grid-cols-[18rem_minmax(0,1fr)]">
      <MeetingRail team={team} meeting={meeting} receivedAt={receivedAt} />

      <div className="flex min-w-0 flex-col gap-5">
        {joinError && (
          <Alert variant="destructive">
            <CircleAlertIcon aria-hidden="true" />
            <AlertDescription>
              You haven&apos;t joined this meeting: {errorMessage(joinError)}
            </AlertDescription>
            <AlertAction>
              <Button variant="outline" size="sm" onClick={onRetryJoin}>
                Try again
              </Button>
            </AlertAction>
          </Alert>
        )}

        {isObserver && (
          <Alert>
            <EyeIcon aria-hidden="true" />
            <AlertDescription>
              You&apos;re observing. You can follow along but can&apos;t change anything or rate.
            </AlertDescription>
          </Alert>
        )}

        <div>
          <div className="flex flex-wrap items-baseline justify-between gap-x-3">
            <h2
              ref={sectionHeadingRef}
              tabIndex={-1}
              className="text-xl font-semibold tracking-tight outline-none"
            >
              {sectionTitle}
            </h2>
            <span className="text-sm text-muted-foreground">
              Section {sectionIndex + 1} of {meeting.agenda.length}
            </span>
          </div>
          <p className="mt-0.5 text-sm text-muted-foreground">{sectionHint(meeting)}</p>
        </div>

        {/* The cards below sit under this section's h2, so their titles are h3. */}
        <SectionHeadingLevel.Provider value={3}>
          {meeting.section === "scorecard" && <ScorecardSection teamId={team.id} />}

          {meeting.section === "ids" && (
            <div className="grid min-w-0 gap-5 xl:grid-cols-12">
              <div className="min-w-0 xl:col-span-8">
                <IssuesSection teamId={team.id} />
              </div>
              <div className="min-w-0 xl:col-span-4">
                <ThisMeetingCard team={team} meeting={meeting} />
              </div>
            </div>
          )}

          {meeting.section === "conclude" && (
            <div className="grid min-w-0 gap-5 xl:grid-cols-12">
              <div className="min-w-0 xl:col-span-7">
                <ThisMeetingCard team={team} meeting={meeting} />
              </div>
              <div className="min-w-0 xl:col-span-5">
                <RatingCard team={team} meeting={meeting} />
              </div>
            </div>
          )}
        </SectionHeadingLevel.Provider>
      </div>
    </div>
  );
}

/** The one-line hint under the section title. */
function sectionHint(meeting: MeetingState): string {
  switch (meeting.section) {
    case "scorecard":
      return `Review the week of ${formatWeek(meeting.scorecard_week)}. Off track? Make it an Issue.`;
    case "ids":
      return "Work the Issues from the top: identify, discuss, solve. Add To-Dos for follow-up.";
    case "conclude":
      return "Recap the new To-Dos, then rate the meeting from 1 to 10.";
  }
}
