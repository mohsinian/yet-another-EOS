import { useInfiniteQuery } from "@tanstack/react-query";
import { client } from "@/lib/api/client";
import { unwrap } from "@/lib/api/errors";
import { queryKeys } from "./keys";

/** How many events one Activity page holds (the API's maximum page is smaller). */
const ACTIVITY_PAGE_SIZE = 50;

/**
 * The team's audit trail, newest first (`GET …/audit`, admins only), one page at a
 * time. Pages are anchored on `next_before` (the id to page from), so a change that
 * lands while reading cannot shift an event from one page to another.
 */
export function useActivity(teamId: string) {
  return useInfiniteQuery({
    queryKey: queryKeys.activity(teamId),
    queryFn: ({ pageParam }) =>
      unwrap(
        client.GET("/api/teams/{team_id}/audit", {
          params: { path: { team_id: teamId }, query: { limit: ACTIVITY_PAGE_SIZE, ...(pageParam ? { before: pageParam } : {}) } },
        }),
      ),
    initialPageParam: undefined as number | undefined,
    getNextPageParam: (page) => page.next_before ?? undefined,
  });
}
