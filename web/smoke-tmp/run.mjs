// Throwaway smoke test (not part of the deliverable). Run from web/:
//   node smoke-tmp/prepare.mjs && npm run build && node smoke-tmp/run.mjs
// It starts the mock API and the standalone Next server (what the Docker image
// runs), checks them, and always shuts both down.
import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { startMockApi } from "./mock-api.mjs";

process.on("warning", (warning) => {
  if (warning.name !== "ExperimentalWarning") console.warn("node warning:", warning.message);
});

const API_PORT = 3998;
const WEB_PORT = 3997;
const API = `http://127.0.0.1:${API_PORT}`;
const WEB = `http://127.0.0.1:${WEB_PORT}`;
const COOKIE = "eos_session=s:u2";

let failures = 0;
function check(name, ok, detail = "") {
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? `  | ${detail}` : ""}`);
  if (!ok) failures += 1;
}

const strip = (html) =>
  html
    .replace(/<script[\s\S]*?<\/script>/g, " ")
    .replace(/<style[\s\S]*?<\/style>/g, " ")
    .replace(/<[^>]+>/g, " ")
    .replace(/&#x27;|&#39;/g, "'")
    .replace(/&amp;/g, "&")
    .replace(/\s+/g, " ")
    .trim();

const count = (haystack, needle) => haystack.split(needle).length - 1;

async function get(url, headers = {}, redirect = "manual") {
  const response = await fetch(url, { headers, redirect });
  const text = await response.text();
  return { status: response.status, headers: response.headers, text };
}

async function waitFor(url, timeoutMs) {
  const deadline = Date.now() + timeoutMs;
  let lastError;
  while (Date.now() < deadline) {
    try {
      const response = await fetch(url, { redirect: "manual" });
      if (response.status < 500) return response.status;
    } catch (error) {
      lastError = error;
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error(`${url} not ready after ${timeoutMs}ms (${lastError?.message ?? "status >= 500"})`);
}

async function rejects(promise) {
  try {
    const value = await promise;
    return { threw: false, value };
  } catch (error) {
    return { threw: true, error };
  }
}

// ---------------------------------------------------------------- 1. pure logic
async function checkPureLogic() {
  console.log("\n== 1. pure logic (unwrap / ApiError / format / routes)");
  const { unwrap, ApiError, isNetworkError } = await import("../src/lib/api/errors.ts");
  const { client } = await import("../src/lib/api/client.ts");
  const { initials, roleLabel } = await import("../src/lib/format.ts");
  const { teamPath, firstTeamPath, LOGIN_PATH } = await import("../src/lib/routes.ts");

  check("initials: two words", initials("Avery Admin") === "AA");
  check("initials: one word", initials("Madonna") === "M");
  check("initials: extra spaces", initials("  Blake   Brooks ") === "BB");
  check("initials: three words takes first and last", initials("Mary Ann Evans") === "ME");
  check("initials: non-ASCII letter", initials("Émile Zola") === "ÉZ");
  check("initials: empty", initials("   ") === "?");

  check("roleLabel", ["admin", "team_member", "observer"].map(roleLabel).join("|") === "Admin|Team member|Observer");
  check("roleLabel: unknown value falls back", roleLabel("wizard") === "wizard");

  check("teamPath", teamPath("team_lead") === "/teams/team_lead");
  check("teamPath escapes", teamPath("a b") === "/teams/a%20b");
  check("firstTeamPath", firstTeamPath({ teams: [{ id: "t1", name: "One" }, { id: "t2", name: "Two" }] }) === "/teams/t1");
  check("firstTeamPath: no teams", firstTeamPath({ teams: [] }) === "/");
  check("LOGIN_PATH", LOGIN_PATH === "/login");

  let outcome = await rejects(unwrap(client.GET("/api/me")));
  check(
    "401 envelope -> ApiError(401, unauthenticated)",
    outcome.threw && outcome.error instanceof ApiError && outcome.error.status === 401 && outcome.error.code === "unauthenticated" && outcome.error.message === "Not signed in",
    outcome.threw ? `${outcome.error.status} ${outcome.error.code} "${outcome.error.message}"` : `resolved with ${JSON.stringify(outcome.value)}`,
  );
  check("ApiError is an Error with name ApiError", outcome.threw && outcome.error instanceof Error && outcome.error.error instanceof Error && outcome.error.name === "ApiError");

  outcome = await rejects(unwrap(client.GET("/api/me", { headers: { cookie: COOKIE } })));
  check(
    "200 -> data (Me for u2)",
    !outcome.threw && outcome.value?.user?.id === "u2" && outcome.value.teams.length === 2,
    outcome.threw ? String(outcome.error) : `${outcome.value.user.name}, teams: ${outcome.value.teams.map((team) => team.name).join(", ")}`,
  );

  outcome = await rejects(unwrap(client.GET("/api/health", { baseUrl: "http://127.0.0.1:3999" })));
  check(
    "network failure -> ApiError(0, network_error)",
    outcome.threw && outcome.error.status === 0 && outcome.error.code === "network_error" && isNetworkError(outcome.error),
    outcome.threw ? `${outcome.error.status} ${outcome.error.code} "${outcome.error.message}"` : "resolved",
  );

  outcome = await rejects(unwrap(client.POST("/api/auth/logout", { headers: { cookie: COOKIE } })));
  check("204 -> resolves to undefined", !outcome.threw && outcome.value === undefined, outcome.threw ? String(outcome.error) : typeof outcome.value);

  outcome = await rejects(unwrap(client.POST("/api/auth/login", { body: { user_id: "nope" } })));
  check("404 envelope -> not_found", outcome.threw && outcome.error.status === 404 && outcome.error.code === "not_found" && outcome.error.message === "Unknown user");

  outcome = await rejects(unwrap(client.POST("/api/auth/login", { body: { user_id: "" } })));
  check(
    "422 envelope -> validation_error with details",
    outcome.threw && outcome.error.status === 422 && outcome.error.code === "validation_error" && Array.isArray(outcome.error.details),
    outcome.threw ? `details=${JSON.stringify(outcome.error.details)}` : "resolved",
  );

  const synthetic = async (result) => rejects(Promise.resolve(result).then(unwrap));
  outcome = await synthetic({ error: "<html>Bad Gateway</html>", response: new Response(null, { status: 502 }) });
  check("non-envelope 502 -> http_error fallback", outcome.threw && outcome.error.code === "http_error" && outcome.error.message === "Can't reach the API." && outcome.error.details === undefined);
  outcome = await synthetic({ error: "Internal Server Error", response: new Response(null, { status: 500 }) });
  check("non-envelope 500 -> generic message", outcome.threw && outcome.error.code === "http_error" && outcome.error.message === "Request failed with status 500.");
  outcome = await synthetic({ error: undefined, response: new Response(null, { status: 503 }) });
  check("error response without body -> still an ApiError", outcome.threw && outcome.error.status === 503 && outcome.error.code === "http_error");
  outcome = await synthetic({ data: undefined, response: new Response(null, { status: 204 }) });
  check("success without body -> undefined", !outcome.threw && outcome.value === undefined);
  outcome = await rejects(unwrap(Promise.reject(new TypeError("Failed to fetch"))));
  check("rejected promise -> network_error", outcome.threw && isNetworkError(outcome.error));

  const constructed = new ApiError(418, "teapot", "I'm a teapot", { a: 1 });
  check("ApiError fields", constructed.status === 418 && constructed.code === "teapot" && constructed.message === "I'm a teapot" && constructed.details?.a === 1 && constructed instanceof ApiError && `${constructed}` === "ApiError: I'm a teapot");
}

// ------------------------------------------------------------- 2. mock API sanity
async function checkMockApi() {
  console.log("\n== 2. mock API follows the contract (sanity check of the test double)");
  let response = await fetch(`${API}/api/health`);
  check("health", response.status === 200 && (await response.json()).status === "ok");

  response = await fetch(`${API}/api/auth/users`);
  const users = await response.json();
  check("auth/users: 9 users, admins first", response.status === 200 && users.length === 9 && users[0].role === "admin");
  check("auth/users: teams attached", users.find((user) => user.id === "u2").teams.map((team) => team.name).join(",") === "Leadership,Sales");

  response = await fetch(`${API}/api/me`);
  check("me without cookie: 401 envelope", response.status === 401 && (await response.json()).error.code === "unauthenticated");

  response = await fetch(`${API}/api/me`, { headers: { cookie: "eos_session=s:bogus" } });
  check("me with unknown session: 401", response.status === 401);

  response = await fetch(`${API}/api/auth/login`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ user_id: "u1" }) });
  const me = await response.json();
  check("login: Me + httpOnly cookie", response.status === 200 && me.user.id === "u1" && me.teams.length === 3 && /eos_session=.*HttpOnly/.test(response.headers.get("set-cookie") ?? ""));
}

// --------------------------------------------------- 3. standalone server routes
async function checkStandalone() {
  console.log("\n== 3. standalone server (production build, what the image runs)");
  const login = await get(`${WEB}/login`);
  const loginText = strip(login.text);
  check("GET /login without a session: 200 (compose healthcheck)", login.status === 200);
  check("/login: title is yet-another-EOS", /<title>yet-another-EOS<\/title>/.test(login.text));
  check("/login: heading and intro line", loginText.includes("Sign in") && loginText.includes("demo workspace with seeded users"));
  check("/login: shows skeleton rows while loading", count(login.text, 'data-slot="skeleton"') >= 6);
  check("/login: h1 is the only h1", count(login.text, "<h1") === 1);
  check("/login: no user data in the server HTML (loads client-side)", !loginText.includes("Avery Admin"));

  const redirects = [
    ["/", "GET / without a session redirects"],
    ["/teams/team_lead", "GET /teams/team_lead without a session redirects"],
    ["/teams/team_lead/meeting", "GET nested team path without a session redirects"],
    ["/does-not-exist", "GET unknown path without a session redirects"],
  ];
  for (const [route, name] of redirects) {
    const result = await get(`${WEB}${route}`);
    check(name, result.status === 307 && result.headers.get("location") === `${WEB}/login`, `${result.status} -> ${result.headers.get("location")}`);
  }

  let result = await get(`${WEB}/favicon.ico`);
  check("GET /favicon.ico is not redirected", result.status === 200, String(result.status));

  const cssPath = login.text.match(/\/_next\/static\/[^"']+?\.css/)?.[0];
  result = cssPath ? await get(`${WEB}${cssPath}`) : { status: 0, text: "" };
  check("static CSS asset is served", result.status === 200 && result.text.length > 1000, cssPath ?? "no css reference found");
  const css = result.text;
  check("CSS: accent is the calm blue for primary and ring", css.includes("--primary:oklch(.55 .17 255)") && css.includes("--ring:oklch(.55 .17 255)"));
  check("CSS: radius 0.5rem", /--radius:\.5rem|--radius:0\.5rem/.test(css));
  check("CSS: status tokens present", ["--status-on-track:", "--status-on-track-foreground:", "--status-off-track:", "--status-off-track-foreground:", "--status-pending:", "--status-pending-foreground:"].every((token) => css.includes(token)));
  check("CSS: light only (no OS dark-mode media query)", !css.includes("prefers-color-scheme"), `${count(css, "prefers-color-scheme")} occurrence(s)`);
  check("CSS: dark utilities are scoped to .dark", !/\.dark\\:[^{]*\{[^}]*\}/.test(css.replace(/:is\(\.dark \*\)/g, "")) && css.includes(":is(.dark *)"));
  check("CSS: no .dark theme variables block", !/\.dark\{--background/.test(css));
  check("CSS: color-scheme light", css.includes("color-scheme:light"));
  check("CSS: tabular numbers", css.includes("tabular-nums"));
  check("CSS: Geist Sans wired as the sans font", css.includes("--font-sans:var(--font-sans)") && /--font-geist-mono/.test(css));
  check("CSS: strong ease-out token", css.includes("--ease-out:cubic-bezier(.23,1,.32,1)") || css.includes("--ease-out:cubic-bezier(0.23, 1, 0.32, 1)"));
  check("CSS: no ease-in on the design system's own components", !/transition[^;]*\bease-in\b(?!-out)/.test(css), `${count(css, "ease-in")} "ease-in" substring(s), ${count(css, "ease-in-out")} of which ease-in-out`);

  result = await get(`${WEB}/robots.txt`);
  check("static-file paths skip the session redirect", result.status === 404, String(result.status));

  const poweredBy = [login.headers, result.headers].some((headers) => headers.has("x-powered-by"));
  check("X-Powered-By header is off", !poweredBy);

  result = await get(`${WEB}/does-not-exist`, { cookie: COOKIE });
  check("unknown path with a session: 404 page", result.status === 404 && strip(result.text).includes("Page not found"), String(result.status));

  result = await get(`${WEB}/teams/team_lead`, { cookie: COOKIE });
  const teamText = strip(result.text);
  check("GET /teams/team_lead with a session: 200", result.status === 200);
  check("team page shell: wordmark + loading skeletons", teamText.includes("yet-another-EOS") && count(result.text, 'data-slot="skeleton"') >= 5);
  check("team page shell: no server error text", !/Application error|Internal Server Error|Digest:/.test(result.text));

  result = await get(`${WEB}/`, { cookie: COOKIE });
  check("GET / with a session: 200 + spinner (client redirects)", result.status === 200 && result.text.includes("animate-spin"));

  result = await get(`${WEB}/login`, { cookie: COOKIE });
  check("GET /login with a session: still 200", result.status === 200);

  result = await get(`${WEB}/teams/team_lead`, { cookie: "eos_session=" });
  check("empty session cookie counts as signed out", result.status === 307);

  // Data-loaded markup, server-rendered by the temporary fixture routes.
  result = await get(`${WEB}/smoke`);
  const picker = strip(result.text);
  check("fixture /smoke: 200", result.status === 200);
  check("picker: groups in order Admins, Team members, Observers", picker.indexOf("Admins") < picker.indexOf("Team members") && picker.indexOf("Team members") < picker.indexOf("Observers"));
  check("picker: 9 rows as buttons", count(result.text, "<button") >= 9 && count(result.text, "<li><button") === 9, `${count(result.text, "<li><button")} rows`);
  check("picker: initials avatar, name and role badge", /AA/.test(picker) && picker.includes("Avery Admin") && picker.includes("Admin"));
  check("picker: team names comma-separated and muted", picker.includes("Leadership, Sales") && /text-muted-foreground[^>]*>Leadership, Sales</.test(result.text));
  check("picker: every seeded name appears", ["Avery Admin", "Blake Brooks", "Casey Cho", "Dana Diaz", "Ellis Evans", "Finley Ford", "Gray Green", "Harper Hill", "Indy Ito"].every((name) => picker.includes(name)));
  check("picker: rows are keyboard-focusable buttons with a visible ring style", count(result.text, "focus-visible:ring-ring") >= 9);

  const headerStart = result.text.indexOf('data-smoke="header-known-team"');
  const headerEnd = result.text.indexOf('data-smoke="header-unknown-team"');
  const knownHeader = strip(result.text.slice(headerStart, headerEnd));
  const unknownHeader = strip(result.text.slice(headerEnd));
  check("header (known team): switcher shows the current team", knownHeader.includes("Leadership") && /aria-label="Switch team"/.test(result.text.slice(headerStart, headerEnd)));
  check("header (known team): avatar initials, name, role badge", knownHeader.includes("BB") && knownHeader.includes("Blake Brooks") && knownHeader.includes("Team member"));
  check("header (unknown team): neutral switcher label", unknownHeader.includes("Select a team"));
  check("header: 56px tall, sticky, bordered", count(result.text, "sticky top-0") === 2 && count(result.text, "h-14") === 2 && count(result.text, "border-b") >= 2);

  result = await get(`${WEB}/teams/team_lead/smoke`);
  const teamPage = strip(result.text);
  check("fixture team page: 200", result.status === 200);
  check("team page: title is the team name", /<h1[^>]*>Leadership<\/h1>/.test(result.text));
  check("team page: four cards in order", ["Scorecard", "Issues", "To-Dos", "Rocks"].every((title) => teamPage.includes(title)) && teamPage.indexOf("Scorecard") < teamPage.indexOf("Issues") && teamPage.indexOf("Issues") < teamPage.indexOf("To-Dos") && teamPage.indexOf("To-Dos") < teamPage.indexOf("Rocks"));
  check("team page: 'Coming next' on each card", count(result.text, "Coming next") === 4, `${count(result.text, "Coming next")}`);
  check("team page: skeleton block in each card", count(result.text.slice(result.text.indexOf("Scorecard")), 'data-slot="skeleton"') === 4);
  check("team page: responsive grid", /grid gap-4 sm:grid-cols-2 xl:grid-cols-4/.test(result.text));

  result = await get(`${WEB}/teams/team_nope/smoke`);
  const noAccess = strip(result.text);
  check("no access: panel text", noAccess.includes("You don't have access to this team") || noAccess.includes("You don&#x27;t have access"));
  check("no access: link back to the first team", /href="\/teams\/team_lead"/.test(result.text) && noAccess.includes("Back to Leadership"));
}

// ---------------------------------------------------------------------- runner
const api = await startMockApi(API_PORT);
let server;
let serverLog = "";
try {
  const standalone = path.join(".next", "standalone");
  fs.cpSync(path.join(".next", "static"), path.join(standalone, ".next", "static"), { recursive: true });
  fs.cpSync("public", path.join(standalone, "public"), { recursive: true });

  server = spawn(process.execPath, [path.join(standalone, "server.js")], {
    env: { ...process.env, PORT: String(WEB_PORT), HOSTNAME: "127.0.0.1", NODE_ENV: "production" },
    stdio: ["ignore", "pipe", "pipe"],
  });
  server.stdout.on("data", (chunk) => (serverLog += chunk));
  server.stderr.on("data", (chunk) => (serverLog += chunk));

  await checkPureLogic();
  await checkMockApi();
  await waitFor(`${WEB}/login`, 30_000);
  await checkStandalone();
} catch (error) {
  failures += 1;
  console.error("\nSMOKE TEST ABORTED:", error);
} finally {
  if (server) server.kill("SIGTERM");
  await new Promise((resolve) => api.close(resolve));
}

const noisy = serverLog.split("\n").filter((line) => /error|warn|unhandled|deprecated/i.test(line));
if (noisy.length) console.log(`\nserver log lines mentioning error/warn (${noisy.length}):\n  ${noisy.slice(0, 20).join("\n  ")}`);
console.log(`\n${failures === 0 ? "ALL CHECKS PASSED" : `${failures} CHECK(S) FAILED`}`);
process.exit(failures === 0 ? 0 : 1);
