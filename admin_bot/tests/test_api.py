import pytest
from httpx import AsyncClient, ASGITransport
from datetime import date, timedelta
from app.main import app
from app.config import DEV_ADMIN_TOKEN, church_today

@pytest.mark.asyncio
async def test_health():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        res = await ac.get("/api/health")
        assert res.status_code == 200
        assert res.json()["status"] == "ok"

@pytest.mark.asyncio
async def test_templates():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        res = await ac.get("/api/templates")
        assert res.status_code == 200
        templates = res.json()
        assert len(templates) >= 6
        template_ids = [t["id"] for t in templates]
        assert "sunday_service" in template_ids
        assert "prayer" in template_ids
        assert "home_group" in template_ids

@pytest.mark.asyncio
async def test_events_flow():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # 1. Read initial events
        res = await ac.get("/api/events")
        assert res.status_code == 200
        data = res.json()
        assert "week" in data
        assert "month" in data
        assert "archive" in data

        # 2. Try creating without auth (should fail 403)
        tomorrow = (church_today() + timedelta(days=1)).strftime("%Y-%m-%d")
        new_event_payload = {
            "template_id": "sunday_service",
            "category": "sunday_service",
            "title_ru": "Тестовое служение",
            "title_en": "Test Service",
            "description_ru": "Описание тестового служения",
            "description_en": "Description",
            "date": tomorrow,
            "time": "11:00",
            "location_ru": "Зал «Европа»",
            "location_en": "Europe Hall",
        }
        res = await ac.post("/api/events", json=new_event_payload)
        assert res.status_code == 403

        # 3. Create with dev admin token
        headers = {"Authorization": f"Bearer {DEV_ADMIN_TOKEN}"}
        res = await ac.post("/api/events", json=new_event_payload, headers=headers)
        assert res.status_code == 201
        created_event = res.json()
        event_id = created_event["id"]
        assert created_event["title_ru"] == "Тестовое служение"

        # 4. Fetch specific event
        res = await ac.get(f"/api/events/{event_id}")
        assert res.status_code == 200
        assert res.json()["id"] == event_id

        # 5. Update event
        update_payload = {"title_ru": "Обновленное тестовое служение"}
        res = await ac.put(f"/api/events/{event_id}", json=update_payload, headers=headers)
        assert res.status_code == 200
        assert res.json()["title_ru"] == "Обновленное тестовое служение"

        # 6. Verify it appears in "week"
        res = await ac.get("/api/events")
        data = res.json()
        week_titles = [e["title_ru"] for e in data["week"]]
        assert "Обновленное тестовое служение" in week_titles

        # 7. Delete event
        res = await ac.delete(f"/api/events/{event_id}", headers=headers)
        assert res.status_code == 204

        # 8. Verify deleted
        res = await ac.get(f"/api/events/{event_id}")
        assert res.status_code == 404

@pytest.mark.asyncio
async def test_admin_verify_endpoint():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Invalid
        res = await ac.post("/api/auth/verify-admin", json={"dev_token": "wrong"})
        assert res.status_code == 200
        assert res.json()["ok"] is False

        # Valid dev token
        res = await ac.post("/api/auth/verify-admin", json={"dev_token": DEV_ADMIN_TOKEN})
        assert res.status_code == 200
        assert res.json()["ok"] is True
        assert res.json()["is_admin"] is True

@pytest.mark.asyncio
async def test_date_boundaries():
    today = church_today()
    headers = {"Authorization": f"Bearer {DEV_ADMIN_TOKEN}"}

    test_events = [
        {"date": today.strftime("%Y-%m-%d"), "label": "Today Event", "expected": "week"},
        {"date": (today + timedelta(days=7)).strftime("%Y-%m-%d"), "label": "Day 7 Event", "expected": "week"},
        {"date": (today + timedelta(days=8)).strftime("%Y-%m-%d"), "label": "Day 8 Event", "expected": "month"},
        {"date": (today + timedelta(days=45)).strftime("%Y-%m-%d"), "label": "Future Event", "expected": "month"},
        {"date": (today - timedelta(days=1)).strftime("%Y-%m-%d"), "label": "Yesterday Event", "expected": "archive"},
        {"date": (today - timedelta(days=7)).strftime("%Y-%m-%d"), "label": "7 Days Ago Event", "expected": "archive"},
        {"date": (today - timedelta(days=9)).strftime("%Y-%m-%d"), "label": "Old Event (Culled)", "expected": None},
    ]

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        for te in test_events:
            payload = {
                "title_ru": te["label"],
                "date": te["date"],
                "time": "12:00",
                "location_ru": "Зал",
            }
            res = await ac.post("/api/events", json=payload, headers=headers)
            assert res.status_code == 201

        # Fetch all categorized
        res = await ac.get("/api/events")
        assert res.status_code == 200
        data = res.json()

        week_titles = [e["title_ru"] for e in data["week"]]
        month_titles = [e["title_ru"] for e in data["month"]]
        archive_titles = [e["title_ru"] for e in data["archive"]]

        assert "Today Event" in week_titles
        assert "Day 7 Event" in week_titles
        assert "Day 8 Event" in month_titles
        assert "Future Event" in month_titles
        assert "Yesterday Event" in archive_titles
        assert "7 Days Ago Event" in archive_titles
        assert "Old Event (Culled)" not in archive_titles
        assert "Old Event (Culled)" not in week_titles
        assert "Old Event (Culled)" not in month_titles

@pytest.mark.asyncio
async def test_sql_ordering_time_asc_and_archive_desc():
    today = church_today()
    headers = {"Authorization": f"Bearer {DEV_ADMIN_TOKEN}"}

    # Insert events on today with different times to verify time sorting
    payload_late = {"title_ru": "Today 19:00", "date": today.strftime("%Y-%m-%d"), "time": "19:00", "location_ru": "Зал"}
    payload_early = {"title_ru": "Today 09:00", "date": today.strftime("%Y-%m-%d"), "time": "09:00", "location_ru": "Зал"}
    payload_mid = {"title_ru": "Today 14:00", "date": today.strftime("%Y-%m-%d"), "time": "14:00", "location_ru": "Зал"}

    # Insert archive events on different days and times to verify reverse sorting
    yesterday = (today - timedelta(days=1)).strftime("%Y-%m-%d")
    two_days_ago = (today - timedelta(days=2)).strftime("%Y-%m-%d")
    payload_arch_yesterday = {"title_ru": "Arch Yesterday", "date": yesterday, "time": "12:00", "location_ru": "Зал"}
    payload_arch_2d_ago = {"title_ru": "Arch 2d Ago", "date": two_days_ago, "time": "12:00", "location_ru": "Зал"}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        for p in [payload_late, payload_early, payload_mid, payload_arch_2d_ago, payload_arch_yesterday]:
            res = await ac.post("/api/events", json=p, headers=headers)
            assert res.status_code == 201

        res = await ac.get("/api/events")
        assert res.status_code == 200
        data = res.json()

        # In week: 09:00 must come before 14:00, which must come before 19:00
        today_events = [e for e in data["week"] if e["date"] == today.strftime("%Y-%m-%d")]
        today_times = [e["time"] for e in today_events]
        assert today_times == sorted(today_times)

        # In archive: yesterday must come before 2 days ago (most recent first)
        arch_titles = [e["title_ru"] for e in data["archive"]]
        idx_yesterday = arch_titles.index("Arch Yesterday")
        idx_2d_ago = arch_titles.index("Arch 2d Ago")
        assert idx_yesterday < idx_2d_ago

