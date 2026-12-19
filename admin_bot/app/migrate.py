from pathlib import Path
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import AsyncEngine

ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"
INITIAL_REVISION = "0001"


def _upgrade(sync_conn) -> None:
    cfg = Config(str(ALEMBIC_INI))
    cfg.attributes["connection"] = sync_conn
    tables = inspect(sync_conn).get_table_names()
    # Databases created by the old Base.metadata.create_all have the 0001 schema but no version table.
    if "events" in tables and "alembic_version" not in tables:
        command.stamp(cfg, INITIAL_REVISION)
    command.upgrade(cfg, "head")


async def run_migrations(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        await conn.run_sync(_upgrade)
