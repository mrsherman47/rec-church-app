from datetime import datetime, date, timedelta
from typing import Optional, List, Dict, Any
from sqlalchemy import select, delete, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession
from .models import Event, Announcement, EventTemplate, SentReminder
from .schemas import (
    EventCreate, EventUpdate, AnnouncementCreate, AnnouncementUpdate, TemplateCreate, TemplateUpdate,
)
from .config import church_today


def parse_date_safe(date_str: str) -> Optional[date]:
    try:
        return datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
    except Exception:
        return None

async def get_categorized_events(db: AsyncSession, ref_date: Optional[date] = None) -> Dict[str, Any]:
    if ref_date is None:
        ref_date = church_today()

    archive_limit = ref_date - timedelta(days=7)
    week_limit = ref_date + timedelta(days=7)

    archive_limit_str = archive_limit.strftime("%Y-%m-%d")

    # Fetch events starting from archive limit using ix_events_date index
    stmt = (
        select(Event)
        .where(Event.date >= archive_limit_str, Event.is_cancelled.is_(False))
        .order_by(Event.date.asc(), Event.time.asc())
    )
    result = await db.execute(stmt)
    all_events = result.scalars().all()

    week_events: List[Event] = []
    month_events: List[Event] = []
    archive_events: List[Event] = []

    for event in all_events:
        ev_date = parse_date_safe(event.date)
        if not ev_date:
            continue

        if ev_date < ref_date:
            # Past event: include in archive only if within the past 7 days
            if ev_date >= archive_limit:
                archive_events.append(event)
        elif ev_date <= week_limit:
            # Upcoming within next 7 days
            week_events.append(event)
        else:
            # Upcoming events beyond the next 7 days (month & future)
            month_events.append(event)

    # Sort week & month chronologically (earliest first)
    week_events.sort(key=lambda e: (e.date, e.time))
    month_events.sort(key=lambda e: (e.date, e.time))

    # Sort archive reverse chronologically (most recently passed first)
    archive_events.sort(key=lambda e: (e.date, e.time), reverse=True)

    return {
        "week": week_events,
        "month": month_events,
        "archive": archive_events,
        "total_active": len(week_events) + len(month_events),
        "total_archive": len(archive_events),
    }

async def get_event_by_id(db: AsyncSession, event_id: int) -> Optional[Event]:
    """Returns a non-cancelled event; cancelled series occurrences behave as deleted."""
    stmt = select(Event).where(Event.id == event_id, Event.is_cancelled.is_(False))
    result = await db.execute(stmt)
    return result.scalar_one_or_none()

async def get_events_between(db: AsyncSession, start: date, end: date) -> List[Event]:
    stmt = (
        select(Event)
        .where(Event.date >= start.isoformat(), Event.date <= end.isoformat(), Event.is_cancelled.is_(False))
        .order_by(Event.date, Event.time)
    )
    return list((await db.execute(stmt)).scalars().all())

async def get_next_event(db: AsyncSession, now: datetime) -> Optional[Event]:
    """First non-cancelled event starting at or after `now` (church local time)."""
    today, hhmm = now.date().isoformat(), now.strftime("%H:%M")
    stmt = (
        select(Event)
        .where(
            Event.is_cancelled.is_(False),
            or_(Event.date > today, and_(Event.date == today, Event.time >= hhmm)),
        )
        .order_by(Event.date, Event.time)
        .limit(1)
    )
    return (await db.execute(stmt)).scalar_one_or_none()

async def create_event(db: AsyncSession, data: EventCreate) -> Event:
    event_dict = data.model_dump()
    new_event = Event(**event_dict)
    db.add(new_event)
    await db.commit()
    await db.refresh(new_event)
    return new_event

async def update_event(db: AsyncSession, event: Event, data: EventUpdate) -> Event:
    update_data = data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(event, field, value)
    if event.series_id is not None:
        event.is_customized = True
    await db.commit()
    await db.refresh(event)
    return event

async def delete_event(db: AsyncSession, event: Event) -> None:
    if event.series_id is not None:
        # Keep the row so the materializer doesn't regenerate this slot.
        event.is_cancelled = True
    else:
        await db.execute(delete(SentReminder).where(SentReminder.event_id == event.id))
        await db.delete(event)
    await db.commit()

async def get_templates(db: AsyncSession) -> List[EventTemplate]:
    stmt = select(EventTemplate).order_by(EventTemplate.created_at, EventTemplate.id)
    return list((await db.execute(stmt)).scalars().all())

async def get_template_by_id(db: AsyncSession, template_id: str) -> Optional[EventTemplate]:
    return await db.get(EventTemplate, template_id)

async def create_template(db: AsyncSession, data: TemplateCreate) -> EventTemplate:
    template = EventTemplate(**data.model_dump())
    db.add(template)
    await db.commit()
    await db.refresh(template)
    return template

async def update_template(db: AsyncSession, template: EventTemplate, data: TemplateUpdate) -> EventTemplate:
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(template, field, value)
    await db.commit()
    await db.refresh(template)
    return template

async def delete_template(db: AsyncSession, template: EventTemplate) -> None:
    await db.delete(template)
    await db.commit()

async def get_active_announcements(db: AsyncSession) -> List[Announcement]:
    stmt = (
        select(Announcement)
        .where(Announcement.is_active == True)
        .order_by(Announcement.priority.desc(), Announcement.created_at.desc())
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())

async def get_all_announcements(db: AsyncSession) -> List[Announcement]:
    stmt = (
        select(Announcement)
        .order_by(Announcement.priority.desc(), Announcement.created_at.desc())
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())

async def get_announcement_by_id(db: AsyncSession, announcement_id: int) -> Optional[Announcement]:
    stmt = select(Announcement).where(Announcement.id == announcement_id)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()

async def create_announcement(db: AsyncSession, data: AnnouncementCreate) -> Announcement:
    ann_dict = data.model_dump()
    new_ann = Announcement(**ann_dict)
    db.add(new_ann)
    await db.commit()
    await db.refresh(new_ann)
    return new_ann

async def update_announcement(db: AsyncSession, announcement: Announcement, data: AnnouncementUpdate) -> Announcement:
    update_data = data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(announcement, field, value)
    await db.commit()
    await db.refresh(announcement)
    return announcement

async def delete_announcement(db: AsyncSession, announcement: Announcement) -> None:
    await db.delete(announcement)
    await db.commit()
