"""Ad-hoc lookups against the dev Postgres (read-only queries)."""
import asyncio
import sys

import asyncpg

SQL = {
    "dbs": "select datname from pg_database where not datistemplate order by 1",
    "tables": """
        select table_name, string_agg(column_name || case when is_nullable = 'YES' then '?' else '' end, ', ' order by ordinal_position) as cols
        from information_schema.tables t
        join information_schema.columns c using (table_schema, table_name)
        where t.table_schema = 'public' and t.table_name <> 'alembic_version'
        group by table_name order by table_name
        """,
    "objects": """
        select c.relkind, n.nspname as schema, c.relname as name
        from pg_class c join pg_namespace n on n.oid = c.relnamespace
        where n.nspname = 'public' and c.relkind in ('r', 'S', 'i', 'v') order by c.relkind, c.relname
        """,
    "functions": """
        select p.proname, pg_get_function_identity_arguments(p.oid) as args,
               pg_get_function_result(p.oid) as result, l.lanname as lang
        from pg_proc p join pg_namespace n on n.oid = p.pronamespace join pg_language l on l.oid = p.prolang
        where n.nspname = 'public' order by 1
        """,
    "triggers": """
        select c.relname as table_name, t.tgname, pg_get_triggerdef(t.oid) as def
        from pg_trigger t join pg_class c on c.oid = t.tgrelid join pg_namespace n on n.oid = c.relnamespace
        where n.nspname = 'public' and not t.tgisinternal order by 1, 2
        """,
    "indexes": """
        select t.relname as table_name, i.relname as index_name, pg_get_indexdef(i.oid) as def
        from pg_index x join pg_class t on t.oid = x.indrelid join pg_class i on i.oid = x.indexrelid
        join pg_namespace n on n.oid = t.relnamespace
        where n.nspname = 'public' order by 1, 2
        """,
    "constraints": """
        select c.conrelid::regclass::text as table_name, c.conname, c.contype,
               pg_get_constraintdef(c.oid) as def
        from pg_constraint c join pg_namespace n on n.oid = c.connamespace
        where n.nspname = 'public' order by 1, 2
        """,
    "sequences": """
        select sequencename, start_value, last_value from pg_sequences where schemaname = 'public' order by 1
        """,
    "version": "select version_num from alembic_version",
}


async def main():
    which = sys.argv[1:] or ["version", "tables"]
    conn = await asyncpg.connect("postgresql://eos:eos@localhost:55432/eos")
    try:
        for name in which:
            rows = await conn.fetch(SQL[name])
            print(f"--- {name} ---")
            for row in rows:
                print("  ", " | ".join(str(v) for v in row.values()))
    finally:
        await conn.close()


asyncio.run(main())
