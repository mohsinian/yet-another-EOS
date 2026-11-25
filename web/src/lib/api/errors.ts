import { z } from "zod";

/** The API's error envelope: `{ "error": { "code", "message", "details?" } }`. */
const errorEnvelope = z.object({
  error: z.object({
    code: z.string(),
    message: z.string(),
    details: z.unknown().optional(),
  }),
});

/** Used when a response is not the API's envelope (a proxy error page, plain text, ...). */
const FALLBACK_MESSAGES: Record<number, string> = {
  401: "Your session has expired. Sign in again.",
  403: "You don't have permission to do that.",
  404: "Not found.",
  422: "Some of the values you sent are invalid.",
  502: "Can't reach the API.",
  503: "The API is unavailable. Try again in a moment.",
  504: "The API took too long to respond.",
};

export class ApiError extends Error {
  /** HTTP status code. `0` when the request never reached the API. */
  readonly status: number;
  /**
   * Machine-readable code: one of the API's codes (`unauthenticated`,
   * `forbidden`, `not_found`, ...), `network_error`, or `http_error` for a
   * response that did not use the API's error envelope.
   */
  readonly code: string;
  /** Optional structured details from the API (for example validation errors). */
  readonly details?: unknown;

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
    // Keeps `instanceof ApiError` working if the class is ever transpiled down.
    Object.setPrototypeOf(this, ApiError.prototype);
  }
}

/** True when the request never reached the API (offline, connection refused, DNS). */
export function isNetworkError(error: unknown): error is ApiError {
  return error instanceof ApiError && error.status === 0;
}

/** What every openapi-fetch result looks like, whichever endpoint it came from. */
type ApiResult = { data?: unknown; error?: unknown; response: Response };

/**
 * Like `unwrap`, but also returns the `Response`, so a caller can tell a 201 from
 * a 200 (`makeIssueFromScore` means something different in each).
 */
export async function unwrapResponse<T extends ApiResult>(
  request: Promise<T>,
): Promise<{ data: NonNullable<T["data"]>; response: Response }> {
  let result: T;
  try {
    result = await request;
  } catch {
    throw new ApiError(0, "network_error", "Can't reach the API.");
  }

  const { data, error, response } = result;
  if (response.ok) {
    return { data: data as NonNullable<T["data"]>, response };
  }
  throw toApiError(error, response.status);
}

/**
 * Turns an openapi-fetch call into its data, or throws an `ApiError`.
 *
 * openapi-fetch never throws for HTTP errors: it returns `{ error, response }`.
 * It does throw when the request itself fails (offline, connection refused, DNS),
 * which becomes an `ApiError` with status `0` and code `network_error`.
 *
 * @example
 * const me = await unwrap(client.GET("/api/me"));
 */
export async function unwrap<T extends ApiResult>(
  request: Promise<T>,
): Promise<NonNullable<T["data"]>> {
  const { data } = await unwrapResponse(request);
  return data;
}

/** A user-facing sentence for any error (an `ApiError` message, else "Something went wrong."). */
export function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong.";
}

/**
 * For a 412 from `If-Match`: the server's current version of the resource, taken
 * from the error's `details.current` (`ScoreCell` for a score, `Issue` for a
 * priority). Undefined for anything else.
 */
export function conflictCurrent<T>(error: unknown): T | undefined {
  if (!(error instanceof ApiError) || error.status !== 412) return undefined;
  const { details } = error;
  if (typeof details !== "object" || details === null || !("current" in details)) {
    return undefined;
  }
  return details.current as T;
}

function toApiError(body: unknown, status: number): ApiError {
  const parsed = errorEnvelope.safeParse(body);
  if (parsed.success) {
    const { code, message, details } = parsed.data.error;
    return new ApiError(status, code, message, details);
  }

  const message = FALLBACK_MESSAGES[status] ?? `Request failed with status ${status}.`;
  return new ApiError(status, "http_error", message);
}
