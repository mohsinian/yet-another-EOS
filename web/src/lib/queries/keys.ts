/**
 * TanStack Query keys. Every key is declared here so a hook and anything that
 * invalidates its cache (a mutation, an SSE event) cannot drift apart.
 */
export const queryKeys = {
  /** The signed-in user and their teams (`GET /api/me`). */
  me: ["me"],
  /** Seeded users for the sign-in screen (`GET /api/auth/users`). */
  loginUsers: ["auth", "users"],
} as const;
