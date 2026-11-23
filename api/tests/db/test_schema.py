"""The migrated database matches the SQLAlchemy models, and the key indexes exist."""

from sqlalchemy import inspect
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncEngine

from app.models import Base


def _columns(connection: Connection) -> set[tuple[str, str, bool]]:
    inspector = inspect(connection)
    return {
        (table, column["name"], column["nullable"])
        for table in inspector.get_table_names()
        if table != "alembic_version"
        for column in inspector.get_columns(table)
    }


def _indexes(connection: Connection) -> dict[str, bool]:
    inspector = inspect(connection)
    return {
        index["name"]: index["unique"]
        for table in inspector.get_table_names()
        for index in inspector.get_indexes(table)
    }


async def test_migrated_columns_match_the_models(engine: AsyncEngine) -> None:
    model_columns = {
        (table.name, column.name, column.nullable)
        for table in Base.metadata.sorted_tables
        for column in table.columns
    }
    async with engine.connect() as connection:
        database_columns = await connection.run_sync(_columns)
    assert database_columns == model_columns


async def test_key_indexes_exist(engine: AsyncEngine) -> None:
    async with engine.connect() as connection:
        indexes = await connection.run_sync(_indexes)
    assert indexes["uq_issues_open_measurable_week"] is True
    assert indexes["uq_meetings_one_active_per_team"] is True
