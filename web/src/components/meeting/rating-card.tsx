"use client";

import { StarIcon } from "lucide-react";
import { useMemo, useRef } from "react";
import { toast } from "sonner";
import { SectionCard } from "@/components/team/section-card";
import { Button } from "@/components/ui/button";
import { errorMessage } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { useChangeHighlight } from "@/lib/change-highlight";
import { useRateMeeting, type MeetingState } from "@/lib/queries/meetings";

type TeamDetail = components["schemas"]["TeamDetail"];

type RatingCardProps = {
  team: TeamDetail;
  meeting: MeetingState;
};

const RATINGS = Array.from({ length: 10 }, (_, index) => index + 1);

/** Rate the meeting 1–10 in Conclude, and see who has rated what so far. */
export function RatingCard({ team, meeting }: RatingCardProps) {
  const rate = useRateMeeting(team.id);
  const isObserver = team.viewer.role === "observer";

  // Who can rate: attendees who aren't observers, in attendee order.
  const raters = useMemo(
    () => meeting.attendees.filter((attendee) => attendee.role !== "observer"),
    [meeting.attendees],
  );
  const ratingByUser = useMemo(
    () => new Map(meeting.ratings.map((rating) => [rating.user.id, rating.rating])),
    [meeting.ratings],
  );

  // This viewer's rating: the in-flight one while saving, else the server's.
  const selected = rate.isPending ? rate.variables?.rating : ratingByUser.get(team.viewer.id);

  const listRef = useRef<HTMLDivElement>(null);
  const signatures = useMemo(() => {
    const map = new Map<string, string>();
    for (const rater of raters) {
      const rating = ratingByUser.get(rater.id);
      map.set(rater.id, rating === undefined ? "" : String(rating));
    }
    return map;
  }, [raters, ratingByUser]);
  useChangeHighlight(listRef, signatures);

  const rated = meeting.ratings.length;
  const meta =
    meeting.average_rating === null || rated === 0
      ? "No ratings yet"
      : `Average ${meeting.average_rating.toFixed(1)} · ${rated} of ${raters.length} rated`;

  function handleRate(rating: number) {
    rate.mutate(
      { meetingId: meeting.id, rating },
      {
        onError: (error) =>
          toast.error("Couldn't save your rating", { description: errorMessage(error) }),
      },
    );
  }

  return (
    <SectionCard id="rate-meeting" title="Rate this meeting" icon={StarIcon} meta={meta}>
      <div className="flex flex-col">
        {isObserver ? (
          <p className="px-4 py-3 text-sm text-muted-foreground">Observers don&apos;t rate meetings.</p>
        ) : (
          <div className="px-4 py-3">
            <p className="text-sm font-medium">Your rating</p>
            <div role="radiogroup" aria-label="Your rating" className="mt-2 grid grid-cols-10 gap-1">
              {RATINGS.map((rating) => (
                <Button
                  key={rating}
                  role="radio"
                  aria-checked={selected === rating}
                  aria-label={`Rate ${rating}`}
                  variant={selected === rating ? "default" : "outline"}
                  className="h-10 px-0 tabular-nums"
                  onClick={() => handleRate(rating)}
                >
                  {rating}
                </Button>
              ))}
            </div>
            <p className="mt-2 text-xs text-muted-foreground">
              You can change it until the meeting ends.
            </p>
          </div>
        )}

        <div ref={listRef} className="border-t">
          <ul aria-label="Ratings" className="divide-y">
            {raters.map((rater) => {
              const rating = ratingByUser.get(rater.id);
              return (
                <li
                  key={rater.id}
                  data-change-key={rater.id}
                  className="flex items-center justify-between gap-2 px-4 py-2"
                >
                  <span className="min-w-0 truncate text-sm">{rater.name}</span>
                  {rating === undefined ? (
                    <span className="shrink-0 text-xs text-muted-foreground">Not rated yet</span>
                  ) : (
                    <span className="shrink-0 text-sm font-semibold tabular-nums">{rating}</span>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      </div>
    </SectionCard>
  );
}
