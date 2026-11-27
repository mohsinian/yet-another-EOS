import createClient from "openapi-fetch";
import type { paths } from "./schema";

/**
 * Typed client for the backend API.
 *
 * Paths are same-origin (`/api/...`). In the Docker stack Caddy routes `/api/*`
 * to the API; in local development the `API_PROXY_URL` rewrite in
 * `next.config.ts` does. The httpOnly session cookie (`eos_session`) is sent
 * with every request.
 */
export const client = createClient<paths>({
  baseUrl: "",
  credentials: "same-origin",
});
