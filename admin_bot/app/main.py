import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .config import PORT, HOST, BOT_TOKEN, ALLOWED_ORIGINS
from .database import engine, AsyncSessionLocal
from .api import router as api_router
from .admin import denied_router, router as admin_router
from .bot import bot, dp, setup_bot
from .seed import init_db

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

if not BOT_TOKEN:
    logger.warning(
        "BOT_TOKEN is not set. Telegram initData HMAC validation is DISABLED. "
        "This is only safe in a local dev environment."
    )

dp.include_router(admin_router)
dp.include_router(denied_router)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 1. Migrate the schema to head, seed defaults, materialize recurring series
    logger.info("Running database migrations...")
    await init_db(engine, AsyncSessionLocal)
    logger.info("Database initialized successfully.")

    # 2. Start Telegram Bot polling if BOT_TOKEN is configured
    tasks: list[asyncio.Task] = []
    if bot and BOT_TOKEN:
        await setup_bot(bot)
        logger.info("Starting Telegram Bot polling...")
        # handle_signals=False: uvicorn owns signal handling for the process.
        tasks.append(asyncio.create_task(dp.start_polling(bot, handle_signals=False)))

    yield

    # Teardown
    for task in tasks:
        task.cancel()
    for task in tasks:
        try:
            await task
        except asyncio.CancelledError:
            pass
    if bot:
        await bot.session.close()
    await engine.dispose()
    logger.info("Shutdown completed.")

app = FastAPI(
    title="REC Church Mini App API",
    description="Backend API and Telegram Bot service for Reconciliation Church WebApp",
    version="1.0.0",
    lifespan=lifespan,
)

# Enable CORS for frontend.
# allow_credentials is intentionally omitted: Telegram auth uses custom headers
# (X-Telegram-Init-Data / Authorization), not cookies, so credentials are not needed.
# In production set ALLOWED_ORIGINS env var to the actual frontend URL.
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)

if __name__ == "__main__":
    import uvicorn
    from pathlib import Path
    module_target = "admin_bot.app.main:app" if Path("admin_bot").is_dir() else "app.main:app"
    uvicorn.run(module_target, host=HOST, port=PORT, reload=True)
