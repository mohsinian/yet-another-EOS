"use client";

import { useQueryClient } from "@tanstack/react-query";
import { LoaderCircleIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { isNetworkError } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { initials, roleLabel, type Role } from "@/lib/format";
import { useLogin, useLoginUsers } from "@/lib/queries/auth";
import { queryKeys } from "@/lib/queries/keys";
import { firstTeamPath } from "@/lib/routes";

type LoginUser = components["schemas"]["LoginUser"];

/** Groups shown in this order; each user appears under their role. */
const GROUPS: ReadonlyArray<{ role: Role; title: string }> = [
  { role: "admin", title: "Admins" },
  { role: "team_member", title: "Team members" },
  { role: "observer", title: "Observers" },
];

export function UserPicker() {
  const loginUsers = useLoginUsers();
  const login = useLogin();
  const queryClient = useQueryClient();
  const router = useRouter();
  const pendingUserId = login.isPending ? login.variables?.user_id : undefined;

  function handleSelect(userId: string) {
    login.mutate(
      { user_id: userId },
      {
        onSuccess: (me) => {
          // Nothing cached before this point belongs to the new session.
          queryClient.clear();
          // The login response is the same `Me` that GET /api/me returns.
          queryClient.setQueryData(queryKeys.me, me);
          router.push(firstTeamPath(me));
        },
        onError: (error) => {
          toast.error("Couldn't sign in", { description: error.message });
        },
      },
    );
  }

  if (loginUsers.isPending) {
    return <UserPickerSkeleton />;
  }

  if (loginUsers.isError) {
    return (
      <ErrorState
        title={isNetworkError(loginUsers.error) ? "Can't reach the API" : "Couldn't load users"}
        message={loginUsers.error.message}
        onRetry={() => void loginUsers.refetch()}
        isRetrying={loginUsers.isFetching}
        className="py-6"
      />
    );
  }

  const users = loginUsers.data;
  if (users.length === 0) {
    return (
      <EmptyState
        title="No users yet"
        message="This workspace has no seeded users to sign in as."
        className="py-6"
      />
    );
  }

  return (
    <div className="space-y-4">
      {GROUPS.map((group) => {
        const members = users.filter((user) => user.role === group.role);
        if (members.length === 0) return null;

        return (
          <div key={group.role}>
            <h2 className="px-2 pb-1 text-xs font-medium text-muted-foreground">{group.title}</h2>
            <ul className="flex flex-col gap-0.5">
              {members.map((user) => (
                <UserRow
                  key={user.id}
                  user={user}
                  isPending={user.id === pendingUserId}
                  disabled={login.isPending}
                  onSelect={handleSelect}
                />
              ))}
            </ul>
          </div>
        );
      })}
    </div>
  );
}

type UserRowProps = {
  user: LoginUser;
  /** True for the row being signed in right now. */
  isPending: boolean;
  disabled: boolean;
  onSelect: (userId: string) => void;
};

function UserRow({ user, isPending, disabled, onSelect }: UserRowProps) {
  const teamNames = user.teams.map((team) => team.name).join(", ");

  return (
    <li>
      <button
        type="button"
        onClick={() => onSelect(user.id)}
        disabled={disabled}
        aria-busy={isPending}
        className="flex w-full items-center gap-3 rounded-lg px-2 py-1.5 text-left transition-colors duration-150 ease-out outline-none hover:bg-muted active:bg-neutral-200 focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-card disabled:pointer-events-none disabled:opacity-60 aria-busy:opacity-100"
      >
        <Avatar size="sm">
          <AvatarFallback className="bg-neutral-200 text-xs font-medium text-neutral-700">
            {isPending ? (
              <LoaderCircleIcon className="size-3 animate-spin" aria-hidden="true" />
            ) : (
              initials(user.name)
            )}
          </AvatarFallback>
        </Avatar>
        {/* Teams under the name, so every role badge lines up in one column. */}
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="truncate font-medium">{user.name}</span>
          {teamNames && (
            <span className="truncate text-xs font-normal text-muted-foreground">{teamNames}</span>
          )}
        </span>
        <Badge variant="secondary">{roleLabel(user.role)}</Badge>
      </button>
    </li>
  );
}

/** Same shape as the loaded list, so nothing jumps when the users arrive. */
function UserPickerSkeleton() {
  return (
    <div role="status" className="space-y-4">
      <span className="sr-only">Loading users…</span>
      {GROUPS.map((group) => (
        <div key={group.role} className="space-y-1.5">
          <Skeleton className="h-3 w-20" />
          <Skeleton className="h-8 w-full" />
        </div>
      ))}
    </div>
  );
}
