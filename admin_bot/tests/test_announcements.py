import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.config import DEV_ADMIN_TOKEN

@pytest.mark.asyncio
async def test_announcements_public_and_auth_protection():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # 1. Public list should succeed without auth
        res = await ac.get("/api/announcements")
        assert res.status_code == 200
        data = res.json()
        assert isinstance(data, list)
        assert len(data) >= 1
        assert data[0]["is_active"] is True
        assert "title_ru" in data[0]

        # 2. Admin endpoints must require authentication (403 without headers)
        res_all = await ac.get("/api/announcements/all")
        assert res_all.status_code == 403

        new_payload = {
            "category": "urgent",
            "badge_ru": "Срочно",
            "badge_en": "Urgent",
            "title_ru": "Внимание! Изменение времени",
            "title_en": "Notice: Time change",
            "text_ru": "Служение начнется на 15 минут позже.",
            "text_en": "Service starts 15 minutes later.",
            "action_type": "none",
            "is_active": True,
            "priority": 20,
        }
        res_create = await ac.post("/api/announcements", json=new_payload)
        assert res_create.status_code == 403

@pytest.mark.asyncio
async def test_announcements_crud_flow():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        headers = {"Authorization": f"Bearer {DEV_ADMIN_TOKEN}"}

        # 1. Get all announcements via admin
        res_all = await ac.get("/api/announcements/all", headers=headers)
        assert res_all.status_code == 200
        initial_count = len(res_all.json())

        # 2. Create new announcement
        new_payload = {
            "category": "team",
            "badge_ru": "В команду",
            "badge_en": "Join Team",
            "title_ru": "Набор звукорежиссеров",
            "title_en": "Sound engineers recruitment",
            "text_ru": "Ищем специалистов по звуку.",
            "text_en": "Looking for audio engineers.",
            "action_type": "team",
            "action_label_ru": "Откликнуться",
            "action_label_en": "Apply Now",
            "is_active": True,
            "priority": 50,
        }
        res_create = await ac.post("/api/announcements", json=new_payload, headers=headers)
        assert res_create.status_code == 201
        created = res_create.json()
        ann_id = created["id"]
        assert created["title_ru"] == "Набор звукорежиссеров"
        assert created["priority"] == 50

        # 3. Verify it is visible in public list at top (due to priority 50)
        res_pub = await ac.get("/api/announcements")
        assert res_pub.status_code == 200
        pub_list = res_pub.json()
        assert pub_list[0]["id"] == ann_id
        assert pub_list[0]["title_ru"] == "Набор звукорежиссеров"

        # 4. Update announcement: change title and deactivate
        update_payload = {
            "title_ru": "Набор звукорежиссеров (Завершен)",
            "is_active": False,
        }
        res_upd = await ac.put(f"/api/announcements/{ann_id}", json=update_payload, headers=headers)
        assert res_upd.status_code == 200
        updated = res_upd.json()
        assert updated["title_ru"] == "Набор звукорежиссеров (Завершен)"
        assert updated["is_active"] is False

        # 5. Verify it is NO LONGER visible in public list
        res_pub2 = await ac.get("/api/announcements")
        assert res_pub2.status_code == 200
        pub_ids = [a["id"] for a in res_pub2.json()]
        assert ann_id not in pub_ids

        # 6. But STILL visible in admin list
        res_all2 = await ac.get("/api/announcements/all", headers=headers)
        assert res_all2.status_code == 200
        admin_ids = [a["id"] for a in res_all2.json()]
        assert ann_id in admin_ids

        # 7. Delete announcement
        res_del = await ac.delete(f"/api/announcements/{ann_id}", headers=headers)
        assert res_del.status_code == 204

        # 8. Verify deleted from admin list
        res_all3 = await ac.get("/api/announcements/all", headers=headers)
        assert ann_id not in [a["id"] for a in res_all3.json()]

        # 9. Test 404 for non-existent announcement
        res_upd_404 = await ac.put(f"/api/announcements/99999", json={"title_ru": "No"}, headers=headers)
        assert res_upd_404.status_code == 404

        res_del_404 = await ac.delete(f"/api/announcements/99999", headers=headers)
        assert res_del_404.status_code == 404

@pytest.mark.asyncio
async def test_announcements_empty_public_list_when_inactive():
    headers = {"Authorization": f"Bearer {DEV_ADMIN_TOKEN}"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Fetch all existing seeded announcements and deactivate them
        res = await ac.get("/api/announcements/all", headers=headers)
        for ann in res.json():
            await ac.put(f"/api/announcements/{ann['id']}", json={"is_active": False}, headers=headers)

        # Public list should now be completely empty []
        res_pub = await ac.get("/api/announcements")
        assert res_pub.status_code == 200
        assert res_pub.json() == []

@pytest.mark.asyncio
async def test_announcements_validation_and_action_types():
    headers = {"Authorization": f"Bearer {DEV_ADMIN_TOKEN}"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Missing required title_ru -> 422
        bad_payload = {"category": "info", "priority": 10}
        res_bad = await ac.post("/api/announcements", json=bad_payload, headers=headers)
        assert res_bad.status_code == 422

        # Test action_type 'event' and 'url'
        ann_event_payload = {
            "category": "info",
            "title_ru": "Анонс со ссылкой на событие",
            "action_type": "event",
            "action_url": "101",
            "action_label_ru": "К событию",
            "priority": 100,
        }
        res_ev = await ac.post("/api/announcements", json=ann_event_payload, headers=headers)
        assert res_ev.status_code == 201
        ev_data = res_ev.json()
        assert ev_data["action_type"] == "event"
        assert ev_data["action_url"] == "101"

        # Verify priority 100 puts it at the very top of public list
        res_pub = await ac.get("/api/announcements")
        assert res_pub.status_code == 200
        top = res_pub.json()[0]
        assert top["id"] == ev_data["id"]
        assert top["priority"] == 100
