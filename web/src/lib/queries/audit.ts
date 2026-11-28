import { useInfiniteQuery, type InfiniteData, type QueryClient } from "@tanstack/react-query";
import { client } from "@/lib/api/client";
import { unwrap } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { queryKeys } from "./keys";

type AuditPage = components["schemas"]["AuditPage"];
export type ActivityData = InfiniteData<AuditPage, number | undefined>;

/** How many events one Activity page holds (the API allows up to 200 per page). */
const ACTIVITY_PAGE_SIZE = 50;

function fetchActivityPage(teamId: string, before: number | undefined): Promise<AuditPage> {
  return unwrap(
    client.GET("/api/teams/{team_id}/audit", {
      params: {
        path: { team_id: teamId },
        query: { limit: ACTIVITY_PAGE_SIZE, ...(before ? { before } : {}) },
      },
    }),
  );
}

/**
 * The team's audit trail, newest first (`GET …/audit`, admins only), one page at a
 * time. Pages are anchored on `next_before` (the id to page from), so a change that
 * lands while reading cannot shift an event from one page to another.
 */
export function useActivity(teamId: string) {
  return useInfiniteQuery({
    queryKey: queryKeys.activity(teamId),
    queryFn: ({ pageParam }) => fetchActivityPage(teamId, pageParam),
    initialPageParam: undefined as number | undefined,
    getNextPageParam: (page) => page.next_before ?? undefined,
  });
}

/**
 * Put the events of `latest` (a fresh newest page) that are newer than everything cached
 * on top of the first page. Returns null when every event of a full page is new: there
 * may be more beyond it, so the caller starts over instead of leaving a gap.
 */
export function prependNewEvents(data: ActivityData, latest: AuditPage): ActivityData | null {
  const newestCachedId = data.pages[0]?.events[0]?.id ?? 0;
  const fresh = latest.events.filter((event) => event.id > newestCachedId);
  if (fresh.length === 0) return data;
  if (fresh.length === latest.events.length && latest.next_before !== null) return null;
  const [first, ...rest] = data.pages;
  if (!first) return null;
  return { ...data, pages: [{ ...first, events: [...fresh, ...first.events] }, ...rest] };
}

/**
 * Bring an open Activity log up to date after a change. Recorded events never change, so
 * the pages already loaded stay correct: with one page loaded it is simply refetched; with
 * more, only the newest page is fetched and its new events go on top, instead of
 * refetching every page the admin has loaded.
 */
export async function refreshActivity(queryClient: QueryClient, teamId: string): Promise<void> {
  const queryKey = queryKeys.activity(teamId);
  const query = queryClient.getQueryCache().find<AuditPage, Error, ActivityData>({ queryKey, exact: true });
  const data = queryClient.getQueryData<ActivityData>(queryKey);
  // No Activity page open (or only its first page loaded): marking it stale is enough.
  if (!query?.isActive() || !data || data.pages.length <= 1) {
    await queryClient.invalidateQueries({ queryKey });
    return;
  }
  const latest = await fetchActivityPage(teamId, undefined);
  const current = queryClient.getQueryData<ActivityData>(queryKey); // another refresh may have landed
  if (!current) return;
  const merged = prependNewEvents(current, latest);
  if (merged === null) await queryClient.resetQueries({ queryKey });
  else queryClient.setQueryData<ActivityData>(queryKey, merged);
}
