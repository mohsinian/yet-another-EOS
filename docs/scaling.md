# Supporting 1,000 companies

> **A design note, not an implementation.** The brief's bonus asks for "a note on supporting 1,000 companies". Only the section *Already in the app* describes code that exists; everything under *What I would change* is a proposal and is not built.

The app already models a company, its time zone, its teams and its users, and every API route is scoped to one team that the server checks against the user's company. Here is what changes, and what doesn't, to run 1,000 companies on one deployment.

## The load, roughly

| | Estimate | Why it is fine or not |
|---|---|---|
| Users | 1,000 companies × ~50 = 50,000 | Rows, not load. |
| Teams | ~5 per company = 5,000 | |
| Scores per year | 5,000 teams × ~7 Measurables × 52 weeks ≈ 1.8 M rows | Small for Postgres; the primary key `(measurable_id, week_start)` is the index every Scorecard read uses. |
| Open live streams at peak | Monday-morning meetings across time zones: maybe 1,000 meetings at once × ~8 people, plus open team pages ≈ 10–20 k SSE connections | The real scaling question (below). |
| Writes | Human speed: scores, Issues, To-Dos, meeting clicks. Tens per second at peak | Postgres is nowhere near a limit. |

## Already in the app
- **Statuses are computed on read** from the data and the company's own time zone (`companies.timezone`), so there is no nightly job and no "week flip" batch per time zone.
- **No duplicate Issues** comes from partial unique indexes, which work the same at any size.
- **The meeting state lives in Postgres**, not in a server's memory, so any API instance can serve any browser, and a restart loses nothing.

## What I would change (proposed, not built)
1. **Tenant isolation as a second wall.** Today isolation is enforced in one place (`team_reader` checks `team.company_id == user.company_id`), and every query filters by team. With 1,000 tenants a single missed filter would leak data, so add `company_id` to every tenant table and turn on **Postgres row-level security**: each request sets `app.company_id` for its transaction and the database itself hides other companies' rows. The existing composite foreign keys (`(id, team_id)`) already stop cross-team links; they extend to company.
2. **Many API instances behind a load balancer.** The API is stateless except for open streams. Each instance holds one Postgres `LISTEN` connection and fans events out to its own browsers; a stream doesn't hold a database connection while it waits (already tested), so one async instance can keep thousands of streams open. Long idle timeouts on the load balancer, and HTTP/2 so a browser's tabs share one connection.
3. **Event fan-out.** Postgres `NOTIFY` is transactional, which is why a rolled-back change never sends an event, and it handles human-speed writes easily. Its limits are that every API instance receives every company's events and that notifications are serialised at commit. When that shows up in metrics, replace it with Redis or NATS (one channel per team) fed by a **transactional outbox** table, so the "no event without a commit" guarantee stays. The broker is isolated in `api/app/realtime/broker.py`, so this is one module.
4. **Database connections.** A connection pooler (PgBouncer in transaction mode) in front of Postgres; the one `LISTEN` connection per instance needs a session-mode connection.
5. **Real logins and sessions.** The seeded user switcher becomes SSO/OIDC per company, the session secret comes from a secret store, and sessions become revocable (a session table or short-lived tokens). Open live streams re-check access periodically, so removing someone from a team also closes their stream.
6. **The clock.** `APP_NOW` and the anchored clock are for the demo and the grader. Production uses the system clock; everything already reads time through the one `Clock` interface (`api/app/clock.py`), so it is a configuration change.
7. **Operations per tenant.** Metrics and rate limits per company, so one busy tenant can't slow the others; the rules report runs per company; migrations are written expand-then-contract so they run with every tenant online.

## Where a single shared database stops being right (proposed)
Shared tables with row-level security suit 1,000 small and mid-sized companies. A very large tenant, or one with data-residency rules, can move to its own database later: every query is already scoped by team (and would be by company), so routing a company to a different connection is a contained change.
