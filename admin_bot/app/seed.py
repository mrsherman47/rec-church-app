from datetime import timedelta
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from .config import church_today
from .migrate import run_migrations
from .models import Announcement, Event, EventSeries, EventTemplate
from .series import materialize_series
from .templates_data import CHURCH_TEMPLATES

# (template id, weekday 0=Mon, time) of the regular weekly gatherings.
DEFAULT_SERIES = [
    ("sunday_service", 6, "11:00"),
    ("home_group", 2, "19:00"),
    ("prayer", 3, "19:30"),
    ("time_code", 5, "18:00"),
]
_TEMPLATE_FIELDS = (
    "category", "title_ru", "title_en", "description_ru", "description_en",
    "location_ru", "location_en", "speaker", "chat_url", "stream_url",
)


async def seed_templates(db: AsyncSession) -> None:
    if (await db.execute(select(EventTemplate.id).limit(1))).first() is not None:
        return
    for template in CHURCH_TEMPLATES:
        db.add(EventTemplate(**template))
        await db.flush()  # distinct created_at per row keeps the original list order
    await db.commit()


async def seed_initial_events(db: AsyncSession) -> None:
    """Seeds weekly series and a welcome announcement into an empty database."""
    has_events = (await db.execute(select(Event.id).limit(1))).first() is not None
    has_series = (await db.execute(select(EventSeries.id).limit(1))).first() is not None
    if has_events or has_series:
        return

    # Starting a week back gives the archive tab real entries right away.
    start = church_today() - timedelta(days=7)
    templates = {t["id"]: t for t in CHURCH_TEMPLATES}
    for template_id, weekday, time in DEFAULT_SERIES:
        tpl = templates[template_id]
        db.add(EventSeries(
            template_id=template_id, weekday=weekday, time=time, start_date=start.isoformat(),
            **{f: tpl.get(f) for f in _TEMPLATE_FIELDS},
        ))

    if (await db.execute(select(Announcement.id).limit(1))).first() is None:
        db.add(Announcement(
            category="team",
            badge_ru="В команду",
            badge_en="Join Team",
            title_ru="Ищем волонтеров в команду медиа и прославления!",
            title_en="We are looking for volunteers for media & worship!",
            text_ru="Если вы умеете играть на инструментах, петь, работать со звуком или видео — присоединяйтесь к служению церкви «Примирение».",
            text_en="If you play musical instruments, sing, do sound engineering or video production, come join our team at Reconciliation Church.",
            action_type="team",
            action_label_ru="Перейти к служениям",
            action_label_en="View Ministries",
            is_active=True,
            priority=10,
        ))
    await db.commit()
    await materialize_series(db, since=start)


async def init_db(engine: AsyncEngine, session_factory: async_sessionmaker) -> None:
    """Migrate to head, seed defaults on an empty DB and materialize upcoming occurrences."""
    await run_migrations(engine)
    async with session_factory() as session:
        await seed_templates(session)
        await seed_initial_events(session)
        await materialize_series(session)
