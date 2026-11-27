"use client";

import { LoaderCircleIcon } from "lucide-react";
import { toast } from "sonner";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { errorMessage } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { useEndMeeting, type MeetingState } from "@/lib/queries/meetings";

type TeamDetail = components["schemas"]["TeamDetail"];

type EndMeetingDialogProps = {
  team: TeamDetail;
  meeting: MeetingState;
  open: boolean;
  onOpenChange: (open: boolean) => void;
};

/**
 * The end-meeting confirmation. Ending is for everyone and can't be undone: the
 * summary freezes, ratings lock. The page turns into the summary by itself once the
 * state says "ended"; this dialog only closes.
 */
export function EndMeetingDialog({ team, meeting, open, onOpenChange }: EndMeetingDialogProps) {
  const end = useEndMeeting(team.id);
  const raters = meeting.attendees.filter((attendee) => attendee.role !== "observer").length;
  const sectionTitle =
    meeting.agenda.find((item) => item.key === meeting.section)?.title ?? meeting.section;

  function handleEnd() {
    end.mutate(
      { meetingId: meeting.id },
      {
        onSuccess: () => onOpenChange(false),
        onError: (error) =>
          toast.error("Couldn't end the meeting", { description: errorMessage(error) }),
      },
    );
  }

  return (
    <AlertDialog open={open} onOpenChange={onOpenChange}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>End the meeting for everyone?</AlertDialogTitle>
          <AlertDialogDescription>
            Everyone moves to the summary, and ratings can&apos;t change after this.{" "}
            {meeting.ratings.length} of {raters} attendees have rated.
            {meeting.section !== "conclude" && <> You&apos;re ending early, in {sectionTitle}.</>}
            {meeting.facilitator.id !== team.viewer.id && (
              <> {meeting.facilitator.name} is facilitating; you&apos;re ending it as an admin.</>
            )}
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel disabled={end.isPending}>Keep going</AlertDialogCancel>
          <AlertDialogAction variant="destructive" onClick={handleEnd} disabled={end.isPending}>
            {end.isPending && <LoaderCircleIcon className="animate-spin" aria-hidden="true" />}
            End meeting
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
