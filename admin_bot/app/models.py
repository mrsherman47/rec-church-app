from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from .database import Base

def utc_now():
    return datetime.now(timezone.utc)

class EventSeries(Base):
    """Weekly recurring event; concrete dated rows in `events` are materialized from it."""
    __tablename__ = "event_series"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    template_id: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, default=None)
    category: Mapped[str] = mapped_column(String(50), default="standard")

    title_ru: Mapped[str] = mapped_column(String(200), nullable=False)
    title_en: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    description_ru: Mapped[str] = mapped_column(Text, nullable=False, default="")
    description_en: Mapped[str] = mapped_column(Text, nullable=False, default="")
    location_ru: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    location_en: Mapped[str] = mapped_column(String(200), nullable=False, default="")

    speaker: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    stream_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    chat_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    registration_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    image_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    weekday: Mapped[int] = mapped_column(Integer, nullable=False)  # 0 = Monday … 6 = Sunday
    time: Mapped[str] = mapped_column(String(5), nullable=False)
    start_date: Mapped[str] = mapped_column(String(10), nullable=False)
    end_date: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

class Event(Base):
    __tablename__ = "events"
    # occurrence_date is the slot the series generated; it stays fixed when an admin moves the
    # occurrence to another date, so the materializer doesn't re-create the original slot.
    __table_args__ = (UniqueConstraint("series_id", "occurrence_date", name="uq_events_series_occurrence"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, index=True)
    series_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("event_series.id", name="fk_events_series_id", ondelete="SET NULL"), nullable=True
    )
    occurrence_date: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    template_id: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, default=None)
    category: Mapped[str] = mapped_column(String(50), default="standard")
    
    title_ru: Mapped[str] = mapped_column(String(200), nullable=False)
    title_en: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    
    description_ru: Mapped[str] = mapped_column(Text, nullable=False, default="")
    description_en: Mapped[str] = mapped_column(Text, nullable=False, default="")
    
    date: Mapped[str] = mapped_column(String(10), nullable=False, index=True)  # YYYY-MM-DD
    time: Mapped[str] = mapped_column(String(5), nullable=False)               # HH:MM
    
    location_ru: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    location_en: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    
    speaker: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    stream_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    chat_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    registration_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    image_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    
    is_cancelled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_customized: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

class EventTemplate(Base):
    __tablename__ = "event_templates"

    id: Mapped[str] = mapped_column(String(50), primary_key=True)
    category: Mapped[str] = mapped_column(String(50), nullable=False, default="standard")
    title_ru: Mapped[str] = mapped_column(String(200), nullable=False)
    title_en: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    description_ru: Mapped[str] = mapped_column(Text, nullable=False, default="")
    description_en: Mapped[str] = mapped_column(Text, nullable=False, default="")
    default_time: Mapped[str] = mapped_column(String(5), nullable=False, default="11:00")
    location_ru: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    location_en: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    speaker: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    chat_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    stream_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

class Subscriber(Base):
    __tablename__ = "subscribers"

    chat_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    language: Mapped[str] = mapped_column(String(5), nullable=False, default="ru")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

class SentReminder(Base):
    __tablename__ = "sent_reminders"
    __table_args__ = (UniqueConstraint("event_id", "kind", name="uq_sent_reminders_event_kind"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("events.id", name="fk_sent_reminders_event_id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

class Announcement(Base):
    __tablename__ = "announcements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, index=True)
    category: Mapped[str] = mapped_column(String(50), default="info")  # team, baptism, urgent, info
    badge_ru: Mapped[str] = mapped_column(String(50), default="Важное")
    badge_en: Mapped[str] = mapped_column(String(50), default="Notice")
    
    title_ru: Mapped[str] = mapped_column(String(200), nullable=False)
    title_en: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    
    text_ru: Mapped[str] = mapped_column(Text, nullable=False, default="")
    text_en: Mapped[str] = mapped_column(Text, nullable=False, default="")
    
    action_type: Mapped[str] = mapped_column(String(50), default="none")  # 'team', 'url', 'event', 'none'
    action_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    action_label_ru: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    action_label_en: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    priority: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
