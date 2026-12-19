# admin_bot — REC Church API + Telegram bot

FastAPI + aiogram 3 + SQLAlchemy 2 (async SQLite). The API contract lives in `../docs/API.md`.

```bash
cp .env.example .env
uv run uvicorn app.main:app --port 8000   # API at /api, bot starts only if BOT_TOKEN is set
uv run pytest -q
```

## Database

- Schema is managed by Alembic (`alembic.ini`, `migrations/`). On startup the app upgrades to head
  automatically. A legacy `church.db` created before Alembic (has `events`, no `alembic_version`) is
  stamped at `0001` and upgraded.
- New migration: change `app/models.py`, then `uv run alembic revision --autogenerate -m "..."`
  and review it (use `batch_alter_table` for SQLite column changes). `uv run alembic check` must be clean.
- Startup seeding (`app/seed.py`): templates from `app/templates_data.py` when `event_templates` is empty;
  weekly series + a welcome announcement only when there are no events and no series at all.

## Recurring series

`event_series` holds weekly gatherings (`weekday` 0 = Monday). `app/series.py::materialize_series`
creates dated `events` rows for the next 42 days; it is idempotent and runs on startup, on series
create/update and on every `GET /api/events`. Each occurrence keeps the slot it was generated for in
`occurrence_date` (unique per series), so an admin can move/edit (`is_customized`) or cancel
(`is_cancelled`) a single occurrence without the materializer recreating it.

## Bot

Пользователям бот отвечает на `/start`: приветствие с краткой информацией для гостей (адрес, время
служения, перевод, Kids Church) и две кнопки: «Открыть приложение» (Web App) и переключатель языка
(Русский / English). Язык по умолчанию берётся из настроек Telegram; `/language` показывает
приветствие на другом языке. Deep link `?start=event_<id>` открывает приложение сразу на событии.
Админам в меню команд добавляется `/admin`, а после `/start` под полем ввода появляется постоянная кнопка «Режим администратора» (то же меню без ввода команды). Для кнопок Web App Telegram требует `https://`.
Напоминаний и команд `/events`, `/next`, `/subscribe` нет; в боте и админ-меню нет эмодзи.

## Управление событиями из чата (только админы)

`app/admin.py`. Доступ — только Telegram ID из `ADMIN_TELEGRAM_IDS` и только в личке с ботом;
остальным `/admin` отвечает отказом, кнопки не-админов игнорируются.

`/admin` → «Ближайшие события» (открыть карточку → ✏️ Изменить / 🗑 Удалить) или «Новое событие»
(пошаговый диалог: название, категория, дата, время, место, спикер, описание, ссылки, English-поля;
необязательные шаги можно пропустить, поле очищается отправкой «-»). `/cancel` прерывает диалог.
Бот пишет в ту же БД, что читает сайт, поэтому изменения видны сразу.

Запускать строго в **одном** процессе uvicorn (без `--workers N`): иначе поллинг бота и SQLite
будут конфликтовать.
