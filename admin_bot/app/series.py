"""Weekly recurring series and materialization of their dated occurrences."""
from datetime import date, timedelta
from typing import List, Optional
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from .config import church_today
from .models import Event, EventSeries, SentReminder
from .schemas import SeriesCreate, SeriesUpdate

# Copied from a series onto each generated occurrence.
CONTENT_FIELDS = (
    "template_id", "category", "title_ru", "title_en", "description_ru", "description_en",
    "location_ru", "location_en", "speaker", "stream_url", "chat_url", "registration_url", "image_url",
)
SCHEDULE_FIELDS = ("weekday", "start_date", "end_date", "is_active")
DEFAULT_HORIZON_DAYS = 42
_materialized_day: Optional[date] = None


def occurrence_dates(series: EventSeries, since: date, until: date) -> List[date]:
    start = max(date.fromisoformat(series.start_date), since)
    if series.end_date:
        until = min(until, date.fromisoformat(series.end_date))
    current = start + timedelta(days=(series.weekday - start.weekday()) % 7)
    dates = []
    while current <= until:
        dates.append(current)
        current += timedelta(weeks=1)
    return dates


def _occurrence(series: EventSeries, day: date) -> Event:
    iso = day.isoformat()
    return Event(
        series_id=series.id, occurrence_date=iso, date=iso, time=series.time,
        **{f: getattr(series, f) for f in CONTENT_FIELDS},
    )


async def materialize_series(
    db: AsyncSession,
    horizon_days: int = DEFAULT_HORIZON_DAYS,
    today: Optional[date] = None,
    since: Optional[date] = None,
) -> int:
    """Create missing occurrences of active series from `since` (default today) to today+horizon.

    Idempotent: slots that already exist (including cancelled or customized ones) are skipped.
    Returns the number of created events.
    """
    global _materialized_day
    today = today or church_today()
    since = since or today
    until = today + timedelta(days=horizon_days)

    series_list = (await db.execute(select(EventSeries).where(EventSeries.is_active.is_(True)))).scalars().all()
    if not series_list:
        _materialized_day = today
        return 0
    rows = await db.execute(
        select(Event.series_id, Event.occurrence_date).where(
            Event.series_id.in_([s.id for s in series_list]),
            Event.occurrence_date >= since.isoformat(),
        )
    )
    existing = {(series_id, day) for series_id, day in rows}

    created = 0
    for series in series_list:
        for day in occurrence_dates(series, since, until):
            if (series.id, day.isoformat()) not in existing:
                db.add(_occurrence(series, day))
                created += 1
    if not created:
        _materialized_day = today
        return 0
    try:
        await db.commit()
    except IntegrityError:
        # A concurrent request materialized the same slots first.
        await db.rollback()
        return 0
    _materialized_day = today
    return created


async def ensure_materialized(db: AsyncSession) -> int:
    """Materialize active series once per Minsk calendar day (or after series mutations)."""
    today = church_today()
    if _materialized_day == today:
        return 0
    return await materialize_series(db, today=today)



async def list_series(db: AsyncSession, active_only: bool = False) -> List[EventSeries]:
    stmt = select(EventSeries).order_by(EventSeries.weekday, EventSeries.time, EventSeries.id)
    if active_only:
        stmt = stmt.where(EventSeries.is_active.is_(True))
    return list((await db.execute(stmt)).scalars().all())


async def get_series(db: AsyncSession, series_id: int) -> Optional[EventSeries]:
    return await db.get(EventSeries, series_id)


async def create_series(db: AsyncSession, data: SeriesCreate) -> EventSeries:
    values = data.model_dump()
    values["start_date"] = values["start_date"] or church_today().isoformat()
    series = EventSeries(**values)
    db.add(series)
    await db.commit()
    await materialize_series(db)
    await db.refresh(series)
    return series


def _future_generated(series_id: int):
    """Upcoming occurrences still owned by the series (not edited or cancelled by an admin)."""
    return (
        Event.series_id == series_id,
        Event.occurrence_date >= church_today().isoformat(),
        Event.is_customized.is_(False),
        Event.is_cancelled.is_(False),
    )


async def _delete_events(db: AsyncSession, where) -> None:
    ids = select(Event.id).where(*where)
    await db.execute(delete(SentReminder).where(SentReminder.event_id.in_(ids)))
    await db.execute(delete(Event).where(*where))


async def update_series(db: AsyncSession, series: EventSeries, data: SeriesUpdate) -> EventSeries:
    changes = data.model_dump(exclude_unset=True)
    schedule_changed = any(f in changes and changes[f] != getattr(series, f) for f in SCHEDULE_FIELDS)
    for field, value in changes.items():
        setattr(series, field, value)

    if schedule_changed:
        # Dates move: drop the generated future slots and let the materializer rebuild them.
        await _delete_events(db, _future_generated(series.id))
    else:
        # Only text/time changed: update in place so event ids (and deep links) stay stable.
        events = (await db.execute(select(Event).where(*_future_generated(series.id)))).scalars().all()
        for event in events:
            event.time = series.time
            for f in CONTENT_FIELDS:
                setattr(event, f, getattr(series, f))
    await db.commit()
    await materialize_series(db)
    await db.refresh(series)
    return series


async def delete_series(db: AsyncSession, series: EventSeries) -> None:
    """Delete the series and its upcoming non-customized occurrences; past and customized ones remain as one-offs."""
    await _delete_events(db, (
        Event.series_id == series.id,
        Event.occurrence_date >= church_today().isoformat(),
        Event.is_customized.is_(False),
    ))
    await db.execute(update(Event).where(Event.series_id == series.id).values(series_id=None))
    await db.delete(series)
    await db.commit()
