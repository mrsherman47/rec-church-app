import os
from datetime import date, datetime, timedelta, timezone
from typing import List
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN: str = os.getenv("BOT_TOKEN", "")
ADMIN_TELEGRAM_IDS: List[int] = [
    int(x.strip()) for x in os.getenv("ADMIN_TELEGRAM_IDS", "").split(",") if x.strip().isdigit()
]
WEB_APP_URL: str = os.getenv("WEB_APP_URL", "http://localhost:5173")
DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./church.db")
_LOCAL_DEV_TOKEN = "admin_secret_dev_token_2026"
_PLACEHOLDER_TOKENS = {"", "CHANGE_ME_IN_PRODUCTION"}
# Without BOT_TOKEN (local dev) the documented dev token works out of the box.
# With BOT_TOKEN set, the dev token is disabled unless explicitly set to a real secret.
_dev_token_raw = os.getenv("DEV_ADMIN_TOKEN", "").strip()
if _dev_token_raw in _PLACEHOLDER_TOKENS:
    DEV_ADMIN_TOKEN: str = "" if BOT_TOKEN else _LOCAL_DEV_TOKEN
else:
    DEV_ADMIN_TOKEN = _dev_token_raw
PORT: int = int(os.getenv("PORT", "8000"))
HOST: str = os.getenv("HOST", "0.0.0.0")

# CORS: comma-separated list of allowed origins.
# In production, set this to the actual frontend URL (e.g. https://your-app.com).
# Default "*" is safe for dev-only because allow_credentials is not set.
_cors_raw = os.getenv("ALLOWED_ORIGINS", "*")
ALLOWED_ORIGINS: List[str] = (
    ["*"] if _cors_raw.strip() == "*"
    else [o.strip() for o in _cors_raw.split(",") if o.strip()]
)

# Telegram initData older than this is rejected (replay protection).
INIT_DATA_MAX_AGE_SECONDS: int = int(os.getenv("INIT_DATA_MAX_AGE_SECONDS", "86400"))

# The church is in Minsk (UTC+3, no DST); schedule buckets follow local date, not server date.
CHURCH_TZ = timezone(timedelta(hours=3), "Europe/Minsk")


def church_today() -> date:
    return datetime.now(CHURCH_TZ).date()
