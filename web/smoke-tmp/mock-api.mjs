// Throwaway smoke-test helper (not part of the deliverable).
// A tiny in-process implementation of the Phase 1 API contract
// (api/openapi.json), backed by api/seed/seed.json, so the web app can be
// exercised without the real backend.
import { createServer } from "node:http";
import fs from "node:fs";
import path from "node:path";

const repoRoot = path.resolve(import.meta.dirname, "../..");

export function loadSeed() {
  return JSON.parse(fs.readFileSync(path.join(repoRoot, "api/seed/seed.json"), "utf8"));
}

/** `LoginUser[]` and a few `Me` payloads, shaped exactly like the contract. */
export function buildMockData(seed) {
  const teamsOf = (userId) =>
    seed.teams
      .filter((team) => seed.memberships.some((m) => m.user_id === userId && m.team_id === team.id))
      .map(({ id, name }) => ({ id, name }));

  const users = seed.users.map((user) => ({
    id: user.id,
    name: user.name,
    role: user.role,
    teams: teamsOf(user.id),
  }));

  const meFor = (userId) => {
    const user = seed.users.find((candidate) => candidate.id === userId);
    if (!user) return null;
    const teams = user.role === "admin" ? seed.teams.map(({ id, name }) => ({ id, name })) : teamsOf(userId);
    return { user: { id: user.id, name: user.name, email: user.email, role: user.role }, company: seed.company, teams };
  };

  return { users, me: Object.fromEntries(seed.users.map((user) => [user.id, meFor(user.id)])) };
}

export async function startMockApi(port, { failAll = false } = {}) {
  const seed = loadSeed();
  const envelope = (code, message, details) => {
    const error = { code, message };
    if (details !== undefined) error.details = details;
    return { error };
  };

  const server = createServer(async (req, res) => {
    const url = new URL(req.url, "http://mock.local");
    const send = (status, body, headers = {}) => {
      res.writeHead(status, { "content-type": "application/json", ...headers });
      res.end(body === undefined ? "" : JSON.stringify(body));
    };
    if (failAll) {
      req.resume();
      return send(503, envelope("unavailable", "Database unreachable"));
    }

    let raw = "";
    for await (const chunk of req) raw += chunk;
    const cookies = Object.fromEntries(
      (req.headers.cookie ?? "")
        .split(";")
        .map((part) => part.trim())
        .filter(Boolean)
        .map((part) => {
          const index = part.indexOf("=");
          return [part.slice(0, index), decodeURIComponent(part.slice(index + 1))];
        }),
    );
    const sessionUserId = cookies.eos_session?.startsWith("s:") ? cookies.eos_session.slice(2) : null;
    const session = sessionUserId ? buildMockData(seed).me[sessionUserId] : null;

    switch (`${req.method} ${url.pathname}`) {
      case "GET /api/health":
        return send(200, { status: "ok", now: new Date().toISOString() });
      case "GET /api/auth/users":
        return send(200, buildMockData(seed).users);
      case "POST /api/auth/login": {
        let body;
        try {
          body = raw ? JSON.parse(raw) : undefined;
        } catch {
          body = undefined;
        }
        const valid =
          body !== null &&
          typeof body === "object" &&
          !Array.isArray(body) &&
          Object.keys(body).every((key) => key === "user_id") &&
          typeof body.user_id === "string" &&
          body.user_id.length > 0 &&
          body.user_id.length <= 64;
        if (!valid) {
          return send(422, envelope("validation_error", "Invalid body", [{ loc: ["body", "user_id"], msg: "Field required" }]));
        }
        const me = buildMockData(seed).me[body.user_id];
        if (!me) return send(404, envelope("not_found", "Unknown user"));
        return send(200, me, { "set-cookie": `eos_session=s:${body.user_id}; HttpOnly; SameSite=Lax; Path=/` });
      }
      case "POST /api/auth/logout":
        return send(204, undefined, {
          "set-cookie": "eos_session=; Max-Age=0; HttpOnly; SameSite=Lax; Path=/",
        });
      case "GET /api/me":
        return session ? send(200, session) : send(401, envelope("unauthenticated", "Not signed in"));
      default:
        return send(404, envelope("not_found", "Not found"));
    }
  });

  await new Promise((resolve) => server.listen(port, "127.0.0.1", resolve));
  return server;
}
