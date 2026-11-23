"""Scratch check of the seeded dev DB: exact values and sequence continuation (rolled back)."""

import asyncio

import asyncpg

URL = "postgresql://eos:eos@localhost:55432/eos"


async def main():
    conn = await asyncpg.connect(URL)
    try:
        tx = conn.transaction()
        await tx.start()
        rows = await conn.fetch("select * from measurables order by sort_order")
        print("measurables:")
        for r in rows:
            print("  ", r["id"], r["goal_type"], r["goal_value"], r["goal_min"], r["goal_max"], r["sort_order"])
        v = await conn.fetchval("select value::text from scores where measurable_id = 'm2' and week_start = '2026-09-07'")
        print("score m2 2026-09-07 text:", v)
        print("distinct score scales:", await conn.fetch("select scale, count(*) from (select scale(value) from scores) s group by 1 order by 1"))
        print("i5 source:", await conn.fetchrow("select source_measurable_id, source_week_start from issues where id = 'i5'"))
        print("t28 done_at:", await conn.fetchval("select done_at from todos where id = 't28'"))
        print("meetings:", await conn.fetch("select id, team_id, current_section, section_started_at, summary from meetings order by id"))
        print("attendees mt1:", [r["user_id"] for r in await conn.fetch("select user_id from meeting_attendees where meeting_id = 'mt1' order by user_id")])
        print("ratings mt2:", await conn.fetch("select user_id, rating, rated_at from meeting_ratings where meeting_id = 'mt2' order by user_id"))
        print("version/updated:", await conn.fetch("select version, updated_at, updated_by from scores limit 1"))
        print("issues versions:", await conn.fetch("select id, priority, version from issues order by id"))
        for sql in (
            "insert into issues (team_id, title, owner_id, created_at) values ('team_lead', 'x', 'u2', now()) returning id",
            "insert into todos (team_id, title, owner_id, due_date, created_at) values ('team_lead', 'x', 'u2', '2026-11-18', now()) returning id",
            "insert into meetings (team_id, facilitator_id, started_at, current_section, section_started_at) values ('team_lead', 'u2', now(), 'ids', now()) returning id",
        ):
            print("new id:", await conn.fetchval(sql))
        await tx.rollback()
        print("rolled back")
    finally:
        await conn.close()


asyncio.run(main())
