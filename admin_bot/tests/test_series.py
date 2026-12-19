from datetime import date, timedelta
import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy import select, text
from app.main import app
from app.config import DEV_ADMIN_TOKEN, church_today
from app.models import Event
from app.series import DEFAULT_HORIZON_DAYS, ensure_materialized, materialize_series

H = {"Authorization": f"Bearer {DEV_ADMIN_TOKEN}"}


def client():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def expected_dates(weekday: int, start: date, end: date):
    return [start + timedelta(days=i) for i in range((end - start).days + 1)
            if (start + timedelta(days=i)).weekday() == weekday]


async def series_events(db, series_id):
    db.expire_all()
    stmt = select(Event).where(Event.series_id == series_id).order_by(Event.occurrence_date)
    return list((await db.execute(stmt)).scalars().all())


async def create_series(ac, **overrides):
    payload = {"title_ru": "Библейская школа", "weekday": (church_today() + timedelta(days=1)).weekday(),
               "time": "18:30", "category": "standard"}
    payload.update(overrides)
    res = await ac.post("/api/series", json=payload, headers=H)
    assert res.status_code == 201, res.text
    return res.json()


async def test_seed_creates_weekly_schedule_and_archive():
    async with client() as ac:
        schedule = (await ac.get("/api/schedule")).json()
        assert [(s["weekday"], s["time"], s["category"]) for s in schedule] == [
            (2, "19:00", "home_group"), (3, "19:30", "prayer"), (5, "18:00", "youth"), (6, "11:00", "sunday_service"),
        ]
        sunday = schedule[-1]
        assert "Европа" in sunday["location_ru"]
        assert sunday["start_date"] == (church_today() - timedelta(days=7)).isoformat()

        data = (await ac.get("/api/events")).json()
        # Series started a week ago: each weekday occurred exactly once in the past 7 days.
        assert data["total_archive"] == 4
        assert all(e["series_id"] is not None for e in data["archive"])
        assert {e["category"] for e in data["week"]} == {"home_group", "prayer", "youth", "sunday_service"}


async def test_materialize_count_idempotent_and_unauthorized(db):
    today = church_today()
    async with client() as ac:
        assert (await ac.post("/api/series", json={"title_ru": "X", "weekday": 1, "time": "10:00"})).status_code == 403
        assert (await ac.get("/api/series")).status_code == 403
        series = await create_series(ac)
    assert series["start_date"] == today.isoformat() and series["is_active"] is True

    events = await series_events(db, series["id"])
    want = expected_dates(series["weekday"], today, today + timedelta(days=DEFAULT_HORIZON_DAYS))
    assert [e.date for e in events] == [d.isoformat() for d in want]
    assert all(e.time == "18:30" and e.title_ru == "Библейская школа" for e in events)

    assert await materialize_series(db) == 0
    assert await ensure_materialized(db) == 0
    assert (await db.execute(text("PRAGMA foreign_keys"))).scalar_one() == 1
    assert (await db.execute(text("PRAGMA journal_mode"))).scalar_one().lower() == "wal"
    async with client() as ac:
        await ac.get("/api/events")
    assert len(await series_events(db, series["id"])) == len(want)

    # Later "today" extends the rolling horizon by exactly the new slots.
    await materialize_series(db, today=today + timedelta(days=7))
    assert len(await series_events(db, series["id"])) == len(want) + 1


async def test_end_date_and_inactive(db):
    today = church_today()
    async with client() as ac:
        bounded = await create_series(ac, end_date=(today + timedelta(days=14)).isoformat())
        inactive = await create_series(ac, title_ru="Пауза", is_active=False)

        schedule_ids = [s["id"] for s in (await ac.get("/api/schedule")).json()]
        all_ids = [s["id"] for s in (await ac.get("/api/series", headers=H)).json()]
        bad = await ac.post("/api/series", headers=H, json={
            "title_ru": "Bad", "weekday": 1, "time": "10:00", "start_date": "2030-02-01", "end_date": "2030-01-01"})
        assert bad.status_code == 422
        assert (await ac.post("/api/series", headers=H, json={"title_ru": "Bad", "weekday": 7, "time": "10:00"})).status_code == 422
        assert (await ac.put(f"/api/series/{bounded['id']}", headers=H,
                             json={"end_date": (today - timedelta(days=30)).isoformat()})).status_code == 422

    bounded_events = await series_events(db, bounded["id"])
    assert len(bounded_events) == len(expected_dates(bounded["weekday"], today, today + timedelta(days=14)))
    assert all(e.date <= bounded["end_date"] for e in bounded_events)
    assert await series_events(db, inactive["id"]) == []
    assert inactive["id"] not in schedule_ids and inactive["id"] in all_ids

    # Re-activating materializes the occurrences.
    async with client() as ac:
        assert (await ac.put(f"/api/series/{inactive['id']}", headers=H, json={"is_active": True})).status_code == 200
    assert len(await series_events(db, inactive["id"])) > 0


async def test_customized_occurrence_survives_series_update(db):
    async with client() as ac:
        series = await create_series(ac)
        first, second = (await series_events(db, series["id"]))[:2]

        res = await ac.put(f"/api/events/{first.id}", headers=H, json={"title_ru": "Особая встреча", "time": "12:00"})
        assert res.status_code == 200
        assert res.json()["is_customized"] is True and res.json()["series_id"] == series["id"]

        res = await ac.put(f"/api/series/{series['id']}", headers=H, json={"title_ru": "Новое название", "time": "19:00"})
        assert res.status_code == 200

    events = {e.id: e for e in await series_events(db, series["id"])}
    assert events[first.id].title_ru == "Особая встреча" and events[first.id].time == "12:00"
    # Text/time-only change updates generated occurrences in place, keeping ids stable.
    assert events[second.id].title_ru == "Новое название" and events[second.id].time == "19:00"


async def test_one_off_edit_is_not_customized():
    async with client() as ac:
        payload = {"title_ru": "Разовое", "date": church_today().isoformat(), "time": "10:00"}
        event = (await ac.post("/api/events", json=payload, headers=H)).json()
        assert event["series_id"] is None and event["is_cancelled"] is False
        res = await ac.put(f"/api/events/{event['id']}", headers=H, json={"title_ru": "Разовое 2"})
        assert res.json()["is_customized"] is False


async def test_cancelled_occurrence_hidden_and_not_regenerated(db):
    async with client() as ac:
        series = await create_series(ac)
        target = (await series_events(db, series["id"]))[0]

        assert (await ac.delete(f"/api/events/{target.id}", headers=H)).status_code == 204
        assert (await ac.get(f"/api/events/{target.id}")).status_code == 404
        data = (await ac.get("/api/events"))
        ids = [e["id"] for bucket in ("week", "month", "archive") for e in data.json()[bucket]]
        assert target.id not in ids

        # Neither the materializer nor a series update brings the slot back.
        await ac.put(f"/api/series/{series['id']}", headers=H, json={"title_ru": "Обновлено"})
    await materialize_series(db)
    slot = [e for e in await series_events(db, series["id"]) if e.occurrence_date == target.occurrence_date]
    assert len(slot) == 1 and slot[0].is_cancelled and slot[0].title_ru == "Библейская школа"


async def test_weekday_change_moves_future_occurrences_only(db):
    today = church_today().isoformat()
    async with client() as ac:
        sunday = next(s for s in (await ac.get("/api/schedule")).json() if s["weekday"] == 6)
        before = await series_events(db, sunday["id"])
        past_ids = {e.id for e in before if e.occurrence_date < today}
        assert past_ids

        res = await ac.put(f"/api/series/{sunday['id']}", headers=H, json={"weekday": 0})
        assert res.status_code == 200 and res.json()["weekday"] == 0

    after = await series_events(db, sunday["id"])
    assert {e.id for e in after if e.occurrence_date < today} == past_ids
    assert all(date.fromisoformat(e.date).weekday() == 6 for e in after if e.occurrence_date < today)
    future = [e for e in after if e.occurrence_date >= today]
    assert future and all(date.fromisoformat(e.date).weekday() == 0 for e in future)


async def test_delete_series_keeps_past_and_customized(db):
    today = church_today().isoformat()
    async with client() as ac:
        home = next(s for s in (await ac.get("/api/schedule")).json() if s["category"] == "home_group")
        events = await series_events(db, home["id"])
        past = [e for e in events if e.occurrence_date < today]
        future = [e for e in events if e.occurrence_date >= today]
        await ac.put(f"/api/events/{future[0].id}", headers=H, json={"speaker": "Гость"})

        assert (await ac.delete(f"/api/series/{home['id']}", headers=H)).status_code == 204
        assert (await ac.delete(f"/api/series/{home['id']}", headers=H)).status_code == 404
        assert home["id"] not in [s["id"] for s in (await ac.get("/api/schedule")).json()]

        for e in past + [future[0]]:
            res = await ac.get(f"/api/events/{e.id}")
            assert res.status_code == 200 and res.json()["series_id"] is None
        for e in future[1:]:
            assert (await ac.get(f"/api/events/{e.id}")).status_code == 404


async def test_schedule_sorted_by_weekday_then_time():
    async with client() as ac:
        await create_series(ac, title_ru="Пн вечер", weekday=0, time="20:00")
        await create_series(ac, title_ru="Пн утро", weekday=0, time="08:00")
        await create_series(ac, title_ru="Вс утро", weekday=6, time="09:00")
        schedule = (await ac.get("/api/schedule")).json()
    keys = [(s["weekday"], s["time"]) for s in schedule]
    assert keys == sorted(keys)
    assert [s["title_ru"] for s in schedule[:2]] == ["Пн утро", "Пн вечер"]
