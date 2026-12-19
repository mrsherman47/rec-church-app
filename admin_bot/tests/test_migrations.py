import sqlite3
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import create_async_engine
from app.database import Base
from app.migrate import run_migrations

HEAD = "0002"
TABLES = {"events", "announcements", "event_series", "event_templates", "subscribers", "sent_reminders"}

# Schema exactly as the pre-alembic app produced it with Base.metadata.create_all.
LEGACY_SCHEMA = """
CREATE TABLE events (
    id INTEGER NOT NULL, template_id VARCHAR(50), category VARCHAR(50) NOT NULL,
    title_ru VARCHAR(200) NOT NULL, title_en VARCHAR(200) NOT NULL,
    description_ru TEXT NOT NULL, description_en TEXT NOT NULL,
    date VARCHAR(10) NOT NULL, time VARCHAR(5) NOT NULL,
    location_ru VARCHAR(200) NOT NULL, location_en VARCHAR(200) NOT NULL,
    speaker VARCHAR(120), stream_url VARCHAR(500), chat_url VARCHAR(500),
    registration_url VARCHAR(500), image_url VARCHAR(500),
    is_template BOOLEAN NOT NULL, created_at DATETIME NOT NULL, PRIMARY KEY (id)
);
CREATE INDEX ix_events_date ON events (date);
CREATE INDEX ix_events_id ON events (id);
CREATE TABLE announcements (
    id INTEGER NOT NULL, category VARCHAR(50) NOT NULL, badge_ru VARCHAR(50) NOT NULL,
    badge_en VARCHAR(50) NOT NULL, title_ru VARCHAR(200) NOT NULL, title_en VARCHAR(200) NOT NULL,
    text_ru TEXT NOT NULL, text_en TEXT NOT NULL, action_type VARCHAR(50) NOT NULL,
    action_url VARCHAR(500), action_label_ru VARCHAR(100), action_label_en VARCHAR(100),
    is_active BOOLEAN NOT NULL, priority INTEGER NOT NULL, created_at DATETIME NOT NULL, PRIMARY KEY (id)
);
CREATE INDEX ix_announcements_id ON announcements (id);
INSERT INTO events VALUES (7, NULL, 'standard', 'Старое событие', '', '', '', '2025-01-01', '10:00',
    'Зал', '', NULL, NULL, NULL, NULL, NULL, 0, '2025-01-01 00:00:00');
INSERT INTO announcements VALUES (3, 'info', 'b', 'b', 'Объявление', '', '', '', 'none', NULL, NULL, NULL,
    1, 0, '2025-01-01 00:00:00');
"""


async def migrate(path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{path}")
    try:
        await run_migrations(engine)
        await run_migrations(engine)  # second run is a no-op
        async with engine.connect() as conn:
            tables = set(await conn.run_sync(lambda c: inspect(c).get_table_names()))
            diff = await conn.run_sync(lambda c: compare_metadata(MigrationContext.configure(c), Base.metadata))
    finally:
        await engine.dispose()
    return tables, diff


def version(path):
    with sqlite3.connect(path) as conn:
        return conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]


async def test_upgrade_empty_database_matches_models(tmp_path):
    path = tmp_path / "fresh.db"
    tables, diff = await migrate(path)
    assert TABLES | {"alembic_version"} <= tables
    assert version(path) == HEAD
    assert diff == []


async def test_legacy_create_all_database_is_stamped_and_upgraded(tmp_path):
    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as conn:
        conn.executescript(LEGACY_SCHEMA)

    tables, diff = await migrate(path)
    assert TABLES <= tables and version(path) == HEAD and diff == []

    with sqlite3.connect(path) as conn:
        conn.row_factory = sqlite3.Row
        event = dict(conn.execute("SELECT * FROM events WHERE id = 7").fetchone())
        assert conn.execute("SELECT title_ru FROM announcements WHERE id = 3").fetchone()[0] == "Объявление"
    assert event["title_ru"] == "Старое событие"
    assert event["series_id"] is None and event["is_cancelled"] == 0 and event["is_customized"] == 0
    assert "is_template" not in event
