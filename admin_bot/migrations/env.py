import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

config = context.config


def do_run_migrations(connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=config.attributes.get("target_metadata"),
        render_as_batch=True,  # SQLite can't ALTER most things in place
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    from app.config import DATABASE_URL
    from app.database import Base
    import app.models  # noqa: F401  (registers tables for autogenerate)

    config.attributes["target_metadata"] = Base.metadata
    engine = create_async_engine(DATABASE_URL)
    async with engine.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await engine.dispose()


connection = config.attributes.get("connection")
if connection is not None:
    # Programmatic run from app.migrate: reuse the app's sync-wrapped connection.
    do_run_migrations(connection)
elif context.is_offline_mode():
    raise SystemExit("Offline (--sql) mode is not supported")
else:
    if config.config_file_name:
        fileConfig(config.config_file_name)
    asyncio.run(run_async_migrations())
