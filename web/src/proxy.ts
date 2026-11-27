import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

const SESSION_COOKIE = "eos_session";

/**
 * Optimistic check only: sends a request without a session cookie to /login.
 * The API is the real gatekeeper; it rejects any request whose cookie is
 * missing, invalid or not allowed to do what was asked.
 */
export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const hasSession = Boolean(request.cookies.get(SESSION_COOKIE)?.value);

  if (!hasSession && pathname !== "/login") {
    return NextResponse.redirect(new URL("/login", request.url));
  }

  return NextResponse.next();
}

export const config = {
  // Everything except /api/*, /_next/*, favicon.ico and files with an
  // extension (images, fonts, ...). The API must stay out so the dev rewrite
  // in next.config.ts still reaches the backend.
  matcher: ["/((?!api/|_next/|favicon\\.ico$|[^/]+\\.[^/]+$).*)"],
};
