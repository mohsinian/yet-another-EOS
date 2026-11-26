"use client";

import { useQueryClient } from "@tanstack/react-query";
import { ChevronDownIcon, LoaderCircleIcon, LogOutIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import type { components } from "@/lib/api/schema";
import { initials, roleLabel } from "@/lib/format";
import { useLogout } from "@/lib/queries/auth";
import { LOGIN_PATH } from "@/lib/routes";

type UserSummary = components["schemas"]["UserSummary"];

export function UserMenu({ user }: { user: UserSummary }) {
  const logout = useLogout();
  const queryClient = useQueryClient();
  const router = useRouter();

  function handleSwitchUser() {
    logout.mutate(undefined, {
      onSuccess: () => {
        // Drop everything cached for the user who is leaving.
        queryClient.clear();
        router.push(LOGIN_PATH);
      },
      onError: (error) => {
        toast.error("Couldn't sign out", { description: error.message });
      },
    });
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        render={<Button variant="ghost" className="pr-1.5" />}
        aria-label={`Account menu (${user.name})`}
      >
        <Avatar size="sm">
          <AvatarFallback className="bg-neutral-200 text-xs font-medium text-neutral-700">
            {initials(user.name)}
          </AvatarFallback>
        </Avatar>
        <span className="hidden max-w-36 truncate md:inline">{user.name}</span>
        <Badge variant="secondary" className="hidden sm:inline-flex">
          {roleLabel(user.role)}
        </Badge>
        <ChevronDownIcon className="text-muted-foreground" aria-hidden="true" />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-56">
        {/* Base UI requires a menu label to sit inside a group. */}
        <DropdownMenuGroup>
          <DropdownMenuLabel className="flex flex-col items-start gap-0.5">
            <span className="text-sm text-foreground">{user.name}</span>
            <span className="truncate font-normal">{user.email}</span>
          </DropdownMenuLabel>
          <DropdownMenuSeparator />
          <DropdownMenuItem onClick={handleSwitchUser} disabled={logout.isPending}>
            {logout.isPending ? (
              <LoaderCircleIcon className="animate-spin" aria-hidden="true" />
            ) : (
              <LogOutIcon aria-hidden="true" />
            )}
            Switch user
          </DropdownMenuItem>
        </DropdownMenuGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
