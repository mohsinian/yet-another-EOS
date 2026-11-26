"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { ErrorState } from "@/components/common/error-state";
import { MeetingRoom } from "@/components/meeting/meeting-room";
import { MeetingSummaryView } from "@/components/meeting/meeting-summary";
import { PageFrame, TeamLoadError } from "@/components/team/team-access";
import { buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/errors";
import { useJoinOnOpen, useMeeting } from "@/lib/queries/meetings";
import { useTeam } from "@/lib/queries/team";
import { teamPath } from "@/lib/routes";

/**
 * One meeting, at one URL for its whole life: the live meeting while it runs, its
 * summary once it has ended. So a refresh, a late join or a reconnect lands on the
 * right thing, and when the facilitator ends the meeting every open browser turns
 * into the summary by itself (the SSE `meeting` event updates this query).
 *
 * Opening a running meeting joins it (see `useJoinOnOpen`).
 */
export default function MeetingPage() {
  const { teamId, meetingId } = useParams<{ teamId: string; meetingId: string }>();
  const team = useTeam(teamId);
  const meeting = useMeeting(teamId, meetingId);
  const join = useJoinOnOpen(teamId, meeting.data, team.data?.viewer.id);

  if (team.isError) {
    return (
      <PageFrame>
        <TeamLoadError error={team.error} onRetry={() => void team.refetch()} isRetrying={team.isFetching} />
      </PageFrame>
    );
  }

  if (meeting.isError) {
    const status = meeting.error instanceof ApiError ? meeting.error.status : undefined;
    return (
      <PageFrame>
        {status === 401 || status === 403 ? (
          <TeamLoadError error={meeting.error} onRetry={() => void meeting.refetch()} isRetrying={meeting.isFetching} />
        ) : status === 404 ? (
          <ErrorState
            title="Meeting not found"
            message="The link may be wrong, or the meeting belongs to another team."
            action={
              <Link href={teamPath(teamId)} className={buttonVariants({ variant: "outline", size: "sm" })}>
                Back to the team
              </Link>
            }
          />
        ) : (
          <ErrorState
            title="Couldn't load the meeting"
            message={meeting.error.message}
            onRetry={() => void meeting.refetch()}
            isRetrying={meeting.isFetching}
          />
        )}
      </PageFrame>
    );
  }

  if (team.isPending || meeting.isPending) return <MeetingPageSkeleton />;

  if (meeting.data.status === "ended") {
    return (
      <PageFrame>
        <MeetingSummaryView team={team.data} meetingId={meetingId} />
      </PageFrame>
    );
  }

  return (
    <PageFrame wide>
      <MeetingRoom
        team={team.data}
        meeting={meeting.data}
        receivedAt={meeting.dataUpdatedAt}
        isJoining={join.isPending}
        joinError={join.error}
        onRetryJoin={() => join.mutate({ meetingId })}
      />
    </PageFrame>
  );
}

/** Same shape as the live meeting (rail + section), so nothing jumps when it loads. */
function MeetingPageSkeleton() {
  return (
    <PageFrame wide>
      <div role="status" aria-label="Loading meeting" className="grid gap-5 lg:grid-cols-[18rem_1fr]">
        <Skeleton className="h-96 rounded-xl" />
        <Skeleton className="h-96 rounded-xl" />
      </div>
    </PageFrame>
  );
}
