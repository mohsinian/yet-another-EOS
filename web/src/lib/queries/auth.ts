import { useMutation, useQuery } from "@tanstack/react-query";
import { client } from "@/lib/api/client";
import { unwrap } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { queryKeys } from "./keys";

type LoginRequest = components["schemas"]["LoginRequest"];

/** The signed-in user (`GET /api/me`). Fails with `ApiError` 401 when the session is gone. */
export function useMe() {
  return useQuery({
    queryKey: queryKeys.me,
    queryFn: () => unwrap(client.GET("/api/me")),
  });
}

/** The seeded users listed on the sign-in screen (`GET /api/auth/users`, public). */
export function useLoginUsers() {
  return useQuery({
    queryKey: queryKeys.loginUsers,
    queryFn: () => unwrap(client.GET("/api/auth/users")),
  });
}

/** Signs in as a seeded user and resolves to the new `Me`. */
export function useLogin() {
  return useMutation({
    mutationFn: (input: LoginRequest) =>
      unwrap(client.POST("/api/auth/login", { body: input })),
  });
}

/** Clears the session cookie. */
export function useLogout() {
  return useMutation({
    mutationFn: () => unwrap(client.POST("/api/auth/logout")),
  });
}
