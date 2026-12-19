from httpx import AsyncClient, ASGITransport
from app.main import app
from app.config import DEV_ADMIN_TOKEN
from app.seed import seed_templates
from app.templates_data import CHURCH_TEMPLATES

H = {"Authorization": f"Bearer {DEV_ADMIN_TOKEN}"}


def client():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_seeded_from_templates_data_in_order_and_idempotent(db):
    await seed_templates(db)
    async with client() as ac:
        templates = (await ac.get("/api/templates")).json()
    assert [t["id"] for t in templates] == [t["id"] for t in CHURCH_TEMPLATES]
    assert templates[0] == {k: CHURCH_TEMPLATES[0][k] for k in templates[0]}


async def test_templates_crud():
    payload = {"id": "baptism", "category": "holiday", "title_ru": "Крещение", "default_time": "12:00"}
    async with client() as ac:
        assert (await ac.post("/api/templates", json=payload)).status_code == 403

        res = await ac.post("/api/templates", json=payload, headers=H)
        assert res.status_code == 201
        assert res.json()["title_en"] == "" and res.json()["speaker"] is None
        assert (await ac.post("/api/templates", json=payload, headers=H)).status_code == 409
        assert (await ac.post("/api/templates", json={**payload, "id": "Bad Slug!"}, headers=H)).status_code == 422
        assert (await ac.post("/api/templates", json={**payload, "id": "x2", "default_time": "9:00"}, headers=H)).status_code == 422

        res = await ac.put("/api/templates/baptism", json={"title_en": "Baptism"}, headers=H)
        assert res.status_code == 200 and res.json()["title_en"] == "Baptism" and res.json()["title_ru"] == "Крещение"
        assert (await ac.put("/api/templates/missing", json={"title_en": "x"}, headers=H)).status_code == 404

        assert (await ac.delete("/api/templates/sunday_service")).status_code == 403
        assert (await ac.delete("/api/templates/sunday_service", headers=H)).status_code == 204
        ids = [t["id"] for t in (await ac.get("/api/templates")).json()]
        assert "sunday_service" not in ids and ids[-1] == "baptism"
        assert (await ac.delete("/api/templates/sunday_service", headers=H)).status_code == 404
