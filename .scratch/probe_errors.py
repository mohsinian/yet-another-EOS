"""Scratch: which SQLAlchemy exception does each kind of failure raise (all rolled back)?"""

import asyncio

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine

URL = "postgresql+asyncpg://eos:eos@localhost:55432/eos"

CASES = {
    "check (priority 6)": "INSERT INTO issues (id, team_id, title, owner_id, priority, created_at) VALUES ('i90', 'team_lead', 'x', 'u2', 6, now())",
    "trigger (observer owner)": "INSERT INTO issues (id, team_id, title, owner_id, created_at) VALUES ('i90', 'team_lead', 'x', 'u5', now())",
    "trigger (not a member)": "INSERT INTO issues (id, team_id, title, owner_id, created_at) VALUES ('i90', 'team_lead', 'x', 'u6', now())",
    "trigger (observer rates)": "INSERT INTO meeting_ratings (meeting_id, user_id, rating, rated_at) VALUES ('mt1', 'u5', 5, now())",
    "fk (todo -> other team issue)": "INSERT INTO todos (id, team_id, title, owner_id, due_date, created_at, source_issue_id) VALUES ('t90', 'team_sales', 'x', 'u6', '2026-11-18', now(), 'i1')",
    "unique (second open issue)": "INSERT INTO issues (id, team_id, title, owner_id, created_at, source_measurable_id, source_week_start) VALUES ('i90', 'team_lead', 'x', 'u2', now(), 'm1', '2026-11-02')",
    "unique (second active meeting)": "INSERT INTO meetings (id, team_id, facilitator_id, started_at, current_section, section_started_at) VALUES ('mt90', 'team_lead', 'u2', now(), 'ids', now()), ('mt91', 'team_lead', 'u2', now(), 'ids', now())",
}


async def main():
    engine = create_async_engine(URL)
    try:
        async with engine.connect() as conn:
            for name, sql in CASES.items():
                try:
                    async with conn.begin_nested():
                        await conn.execute(text(sql))
                except SQLAlchemyError as exc:
                    print(f"{name}: {type(exc).__name__} | orig={type(exc.orig).__name__} | pgcode={getattr(exc.orig, 'pgcode', None) if hasattr(exc, 'orig') else None} | sqlstate={getattr(exc.orig, 'sqlstate', None)}")
                else:
                    print(f"{name}: ACCEPTED")
            await conn.rollback()
    finally:
        await engine.dispose()
    # unreachable database
    bad = create_async_engine("postgresql+asyncpg://eos:eos@127.0.0.1:1/eos")
    try:
        async with bad.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as exc:
        print("unreachable:", type(exc).__name__, "| mro:", [c.__name__ for c in type(exc).__mro__][:5], "| is SQLAlchemyError:", isinstance(exc, SQLAlchemyError), "| is OSError:", isinstance(exc, OSError))
    finally:
        await bad.dispose()
    bad_user = create_async_engine("postgresql+asyncpg://eos:wrong@localhost:55432/eos")
    try:
        async with bad_user.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as exc:
        print("bad password:", type(exc).__name__, "| is SQLAlchemyError:", isinstance(exc, SQLAlchemyError), "| is OSError:", isinstance(exc, OSError))
    finally:
        await bad_user.dispose()
    no_db = create_async_engine("postgresql+asyncpg://eos:eos@localhost:55432/does_not_exist")
    try:
        async with no_db.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as exc:
        print("missing database:", type(exc).__name__, "| is SQLAlchemyError:", isinstance(exc, SQLAlchemyError), "| is OSError:", isinstance(exc, OSError))
    finally:
        await no_db.dispose()


asyncio.run(main())
