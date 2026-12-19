import hashlib
import hmac
import json
import time
import urllib.parse

import pytest
from httpx import AsyncClient, ASGITransport

from app import auth
from app.main import app
from app.config import DEV_ADMIN_TOKEN

BOT_TOKEN = "123456:TEST"


def make_init_data(user_id: int, auth_date: int, bot_token: str = BOT_TOKEN) -> str:
    fields = {"auth_date": str(auth_date), "user": json.dumps({"id": user_id, "first_name": "T"})}
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(fields)


@pytest.fixture
def prod_auth(monkeypatch):
    monkeypatch.setattr(auth, "BOT_TOKEN", BOT_TOKEN)
    monkeypatch.setattr(auth, "ADMIN_TELEGRAM_IDS", [42])


def test_local_dev_defaults():
    # No BOT_TOKEN in tests: documented local dev token must work.
    assert DEV_ADMIN_TOKEN == "admin_secret_dev_token_2026"
    assert auth.is_admin_id(999)


def test_valid_init_data_admin(prod_auth):
    ok, user = auth.validate_telegram_init_data(make_init_data(42, int(time.time())))
    assert ok and user["id"] == 42
    assert auth.is_user_admin(user)


def test_non_admin_and_forged_and_expired(prod_auth):
    ok, user = auth.validate_telegram_init_data(make_init_data(7, int(time.time())))
    assert ok and not auth.is_user_admin(user)

    forged = make_init_data(42, int(time.time()), bot_token="999:OTHER")
    assert auth.validate_telegram_init_data(forged) == (False, None)

    expired = make_init_data(42, int(time.time()) - 2 * 86400)
    assert auth.validate_telegram_init_data(expired) == (False, None)


def test_no_admin_ids_with_bot_token_denies_everyone(monkeypatch):
    monkeypatch.setattr(auth, "BOT_TOKEN", BOT_TOKEN)
    monkeypatch.setattr(auth, "ADMIN_TELEGRAM_IDS", [])
    assert not auth.is_admin_id(42)


def test_empty_dev_token_never_matches(monkeypatch):
    monkeypatch.setattr(auth, "DEV_ADMIN_TOKEN", "")
    assert not auth.is_dev_token("")
    assert not auth.is_dev_token("anything")


@pytest.mark.asyncio
async def test_init_data_header_grants_admin_api(prod_auth):
    payload = {"title_ru": "Через initData", "date": "2030-01-05", "time": "10:00"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        res = await ac.post("/api/events", json=payload,
                            headers={"X-Telegram-Init-Data": make_init_data(42, int(time.time()))})
        assert res.status_code == 201
        res = await ac.post("/api/events", json=payload,
                            headers={"X-Telegram-Init-Data": make_init_data(7, int(time.time()))})
        assert res.status_code == 403


@pytest.mark.asyncio
@pytest.mark.parametrize("field,value", [("date", "05.01.2030"), ("date", "2030-13-01"), ("time", "25:00"), ("time", "9:00")])
async def test_event_date_time_validation(field, value):
    payload = {"title_ru": "Bad", "date": "2030-01-05", "time": "10:00", field: value}
    headers = {"Authorization": f"Bearer {DEV_ADMIN_TOKEN}"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        assert (await ac.post("/api/events", json=payload, headers=headers)).status_code == 422
