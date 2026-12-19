from datetime import date, datetime, time, timedelta
from typing import List
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from .config import CHURCH_TZ
from .models import Event, SentReminder

REMINDER_KIND = "3h"
REMINDER_WINDOW = timedelta(hours=3)


def event_start(event: Event) -> datetime:
    return datetime.combine(date.fromisoformat(event.date), time.fromisoformat(event.time), tzinfo=CHURCH_TZ)


async def select_due_reminders(db: AsyncSession, now: datetime) -> List[Event]:
    """Non-cancelled events starting within (now, now + 3h] that haven't been reminded yet."""
    now = now.astimezone(CHURCH_TZ)
    until = now + REMINDER_WINDOW
    already_sent = select(SentReminder.event_id).where(SentReminder.kind == REMINDER_KIND)
    stmt = (
        select(Event)
        .where(
            Event.is_cancelled.is_(False),
            Event.date >= now.date().isoformat(),
            Event.date <= until.date().isoformat(),
            Event.id.not_in(already_sent),
        )
        .order_by(Event.date, Event.time)
    )
    candidates = (await db.execute(stmt)).scalars().all()
    return [e for e in candidates if now < event_start(e) <= until]
