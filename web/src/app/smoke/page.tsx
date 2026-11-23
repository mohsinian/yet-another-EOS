// TEMPORARY smoke fixture (removed before delivery): server-renders the
// data-loaded states with a pre-filled query cache.
import { HydrationBoundary, QueryClient, dehydrate } from "@tanstack/react-query";
import { UserPicker } from "@/components/auth/user-picker";
import { AppHeader } from "@/components/shell/app-header";
import { queryKeys } from "@/lib/queries/keys";
import mockData from "../../../smoke-tmp/mock-data.json";

export default function SmokePage() {
  const queryClient = new QueryClient();
  queryClient.setQueryData(queryKeys.me, mockData.me.u2);
  queryClient.setQueryData(queryKeys.loginUsers, mockData.users);
  const state = dehydrate(queryClient);

  return (
    <HydrationBoundary state={state}>
      <section data-smoke="picker">
        <UserPicker />
      </section>
      <section data-smoke="header-known-team">
        <AppHeader teamId="team_lead" />
      </section>
      <section data-smoke="header-unknown-team">
        <AppHeader teamId="team_nope" />
      </section>
    </HydrationBoundary>
  );
}
