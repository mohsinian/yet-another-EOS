// TEMPORARY smoke fixture (removed before delivery): the real team page with a
// pre-filled `me` query, so its data-loaded markup is server-rendered.
import { HydrationBoundary, QueryClient, dehydrate } from "@tanstack/react-query";
import TeamPage from "../page";
import { queryKeys } from "@/lib/queries/keys";
import mockData from "../../../../../smoke-tmp/mock-data.json";

export default function SmokeTeamPage() {
  const queryClient = new QueryClient();
  queryClient.setQueryData(queryKeys.me, mockData.me.u2);
  const state = dehydrate(queryClient);

  return (
    <HydrationBoundary state={state}>
      <TeamPage />
    </HydrationBoundary>
  );
}
