import hashlib
import hmac
import json
import time
import urllib.parse
from typing import Optional, Dict, Any, Tuple
from fastapi import Header, HTTPException, status
from .config import BOT_TOKEN, ADMIN_TELEGRAM_IDS, DEV_ADMIN_TOKEN, INIT_DATA_MAX_AGE_SECONDS

def validate_telegram_init_data(init_data: str) -> Tuple[bool, Optional[Dict[str, Any]]]:
    """
    Validates Telegram WebApp initData string using HMAC-SHA256 according to Telegram documentation.
    """
    if not init_data:
        return False, None

    try:
        parsed_data = dict(urllib.parse.parse_qsl(init_data, keep_blank_values=True))
        if "hash" not in parsed_data:
            return False, None

        received_hash = parsed_data.pop("hash")
        
        # Sort keys alphabetically and format as key=value\n
        data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(parsed_data.items()))

        if not BOT_TOKEN:
            # If no bot token is set in development, we inspect the user object directly
            user_raw = parsed_data.get("user")
            user = json.loads(user_raw) if user_raw else {}
            return True, user

        # secret_key = HMAC_SHA256(bot_token, "WebAppData")
        secret_key = hmac.new(b"WebAppData", BOT_TOKEN.encode("utf-8"), hashlib.sha256).digest()
        calculated_hash = hmac.new(secret_key, data_check_string.encode("utf-8"), hashlib.sha256).hexdigest()

        if hmac.compare_digest(calculated_hash, received_hash):
            auth_date = int(parsed_data.get("auth_date", "0"))
            if time.time() - auth_date > INIT_DATA_MAX_AGE_SECONDS:
                return False, None
            user_raw = parsed_data.get("user")
            user = json.loads(user_raw) if user_raw else {}
            return True, user

        return False, None
    except Exception:
        return False, None

def is_user_admin(user: Optional[Dict[str, Any]]) -> bool:
    """
    Checks if Telegram user is in the configured admin IDs list.
    With no admin IDs configured, any user is admin only in local dev (no BOT_TOKEN).
    """
    if not user:
        return False
    user_id = user.get("id")
    if not user_id:
        return False
    return is_admin_id(user_id)


def is_admin_id(user_id: int) -> bool:
    if not ADMIN_TELEGRAM_IDS:
        return not BOT_TOKEN
    return user_id in ADMIN_TELEGRAM_IDS


def is_dev_token(token: Optional[str]) -> bool:
    if not DEV_ADMIN_TOKEN or not token:
        return False
    return hmac.compare_digest(token.encode("utf-8"), DEV_ADMIN_TOKEN.encode("utf-8"))

async def require_admin(
    x_telegram_init_data: Optional[str] = Header(None, alias="X-Telegram-Init-Data"),
    authorization: Optional[str] = Header(None, alias="Authorization"),
) -> Dict[str, Any]:
    """
    FastAPI dependency that enforces admin access either via Telegram initData or Dev Token.
    """
    # 1. Check Dev Token
    if authorization:
        token = authorization.removeprefix("Bearer ").strip()
        if is_dev_token(token):
            return {"id": 1, "username": "dev_admin", "first_name": "Dev Admin"}

    # 2. Check Telegram InitData
    if x_telegram_init_data:
        is_valid, user = validate_telegram_init_data(x_telegram_init_data)
        if is_valid and is_user_admin(user):
            return user or {}

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Admin access required: Invalid or unauthorized Telegram initData / token",
    )
