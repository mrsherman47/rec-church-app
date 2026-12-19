import os
import tempfile

# Must run before any `app` import: isolate tests from the developer's .env and church.db.
_db_dir = tempfile.mkdtemp(prefix="rec-tests-")
TEST_DB_PATH = os.path.join(_db_dir, "test.db")
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{TEST_DB_PATH}"
os.environ["BOT_TOKEN"] = ""
os.environ["ADMIN_TELEGRAM_IDS"] = ""
os.environ["DEV_ADMIN_TOKEN"] = ""

import pytest_asyncio
from app.database import engine, AsyncSessionLocal
from app.seed import init_db

@pytest_asyncio.fixture(autouse=True)
async def setup_db():
    # Same path as app startup: alembic upgrade head + seeding + materialization.
    await init_db(engine, AsyncSessionLocal)
    yield
    await engine.dispose()
    os.remove(TEST_DB_PATH)


@pytest_asyncio.fixture
async def db():
    async with AsyncSessionLocal() as session:
        yield session
