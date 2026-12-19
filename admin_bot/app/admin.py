"""Управление событиями прямо в чате с ботом.

Доступ только у Telegram ID из ADMIN_TELEGRAM_IDS (.env). Бот пишет в ту же БД, что читает
сайт (через API), поэтому изменения видны на сайте сразу, без отдельной «выгрузки».

Сценарии: /admin → список ближайших событий / новое событие / открыть веб-панель.
/cancel прерывает любой диалог.
"""
import html
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Callable, Optional

from aiogram import F, Router, types
from aiogram.filters import BaseFilter, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from pydantic import ValidationError

from . import crud
from .auth import is_admin_id
from .bot import ADMIN_BUTTON_TEXT, app_button, format_day, with_query
from .config import WEB_APP_URL, church_today
from .database import AsyncSessionLocal
from .schemas import EventCreate, EventUpdate
from .series import materialize_series

logger = logging.getLogger(__name__)

LIST_DAYS = 60
LIST_LIMIT = 15


class AdminOnly(BaseFilter):
    """Пропускает только админов и только в личном чате с ботом."""

    async def __call__(self, event: types.Message | types.CallbackQuery) -> bool:
        user = event.from_user
        message = event if isinstance(event, types.Message) else event.message
        if not user or not message or message.chat.type != "private":
            return False
        return is_admin_id(user.id)


router = Router(name="admin")
router.message.filter(AdminOnly())
router.callback_query.filter(AdminOnly())


class Form(StatesGroup):
    value = State()


# ---------- Поля события и их разбор ----------

def text_parser(max_len: int) -> Callable[[str], str]:
    def parse(raw: str) -> str:
        value = raw.strip()
        if len(value) > max_len:
            raise ValueError(f"Слишком длинно ({len(value)} симв.), максимум {max_len}.")
        return value
    return parse


def parse_date(raw: str) -> str:
    value = raw.strip().lower()
    today = church_today()
    if value in {"сегодня", "today"}:
        return today.isoformat()
    if value in {"завтра", "tomorrow"}:
        return (today + timedelta(days=1)).isoformat()
    for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%d.%m.%y"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError("Не понял дату. Напишите так: 25.12.2026 (или «завтра»).")


def parse_time(raw: str) -> str:
    match = re.fullmatch(r"([01]?\d|2[0-3])[:.]([0-5]\d)", raw.strip())
    if not match:
        raise ValueError("Не понял время. Напишите так: 18:30.")
    return f"{int(match.group(1)):02d}:{match.group(2)}"


def parse_url(raw: str) -> str:
    value = raw.strip()
    if not re.match(r"^https?://\S+$", value):
        raise ValueError("Нужна ссылка, начинающаяся с http:// или https://")
    if len(value) > 500:
        raise ValueError("Ссылка слишком длинная (максимум 500 символов).")
    return value


CATEGORIES = [
    ("sunday_service", "Воскресное служение"),
    ("home_group", "Домашняя группа"),
    ("prayer", "Молитва"),
    ("youth", "Молодёжь"),
    ("men", "Мужская встреча"),
    ("holiday", "Праздник"),
    ("standard", "Другое"),
]
CATEGORY_LABELS = dict(CATEGORIES)


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    parse: Callable[[str], str]
    required: bool = False
    hint: str = ""
    choices: list = field(default_factory=list)
    nullable: bool = False  # в БД пустое значение хранится как NULL, а не как ""


FIELDS = [
    Field("title_ru", "Название", text_parser(200), required=True, hint="Например: Молодёжная встреча"),
    Field("category", "Категория", text_parser(50), choices=CATEGORIES),
    Field("date", "Дата", parse_date, required=True, hint="Например: 25.12.2026, «сегодня» или «завтра»"),
    Field("time", "Время начала", parse_time, required=True, hint="Например: 18:30"),
    Field("location_ru", "Место", text_parser(200), hint="Например: Главный зал"),
    Field("speaker", "Спикер", text_parser(120), nullable=True),
    Field("description_ru", "Описание", text_parser(4000), hint="Можно в несколько строк"),
    Field("registration_url", "Ссылка на регистрацию", parse_url, nullable=True),
    Field("stream_url", "Ссылка на трансляцию", parse_url, nullable=True),
    Field("chat_url", "Ссылка на чат", parse_url, nullable=True),
    Field("image_url", "Ссылка на картинку", parse_url, nullable=True),
    Field("title_en", "Название (English)", text_parser(200)),
    Field("location_en", "Место (English)", text_parser(200)),
    Field("description_en", "Описание (English)", text_parser(4000)),
]
BY_KEY = {f.key: f for f in FIELDS}
CLEAR_WORDS = {"-", "—", "удалить", "очистить"}


# ---------- Клавиатуры и тексты ----------

def kb(*rows: list[InlineKeyboardButton]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=list(rows))


def btn(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def menu_markup() -> InlineKeyboardMarkup:
    return kb(
        [btn("Ближайшие события", "adm:list")],
        [btn("Новое событие", "adm:new")],
        [app_button("Веб-панель (серии, объявления)", with_query(WEB_APP_URL, mode="admin"))],
        [app_button("Как видят пользователи", WEB_APP_URL)],
    )


def card(values: dict[str, Any], event_id: Optional[int] = None) -> str:
    def v(key: str) -> str:
        return html.escape(str(values.get(key) or "—"))

    category = CATEGORY_LABELS.get(values.get("category") or "standard", values.get("category"))
    lines = [f"<b>{v('title_ru')}</b>" + (f"  <i>#{event_id}</i>" if event_id else "")]
    if values.get("date"):
        lines.append(f"Дата: {format_day(values['date'], 'ru')}, {v('time')}")
    lines.append(f"Категория: {html.escape(str(category))}")
    lines.append(f"Место: {v('location_ru')}")
    lines.append(f"Спикер: {v('speaker')}")
    for key, label in (("registration_url", "Регистрация"), ("stream_url", "Трансляция"),
                       ("chat_url", "Чат"), ("image_url", "Картинка")):
        if values.get(key):
            lines.append(f"{label}: {v(key)}")
    description = values.get("description_ru")
    if description:
        short = description if len(description) <= 400 else description[:400].rstrip() + "…"
        lines.append(f"\n{html.escape(short)}")
    if values.get("title_en") or values.get("description_en"):
        lines.append(f"\nEnglish: {v('title_en')}")
    return "\n".join(lines)


def event_values(event) -> dict[str, Any]:
    return {f.key: getattr(event, f.key) for f in FIELDS}


async def show_menu(message: types.Message) -> None:
    await message.answer(
        "<b>Управление REC Church</b>\n\nЧто делаем?", parse_mode="HTML", reply_markup=menu_markup()
    )


# ---------- Меню и список ----------

@router.message(Command("admin"))
@router.message(F.text == ADMIN_BUTTON_TEXT)  # кнопка под полем ввода; прерывает и незавершённый диалог
async def cmd_admin(message: types.Message, state: FSMContext):
    await state.clear()
    await show_menu(message)


@router.message(Command("cancel"))
async def cmd_cancel(message: types.Message, state: FSMContext):
    if await state.get_state() is None:
        await message.answer("Нечего отменять. Меню: /admin")
        return
    await state.clear()
    await message.answer("Отменено. Меню: /admin")


@router.callback_query(F.data == "adm:menu")
async def cb_menu(cb: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await cb.answer()
    await show_menu(cb.message)


@router.callback_query(F.data == "adm:cancel")
async def cb_cancel(cb: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await cb.answer("Отменено")
    await show_menu(cb.message)


@router.callback_query(F.data == "adm:list")
async def cb_list(cb: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await cb.answer()
    today = church_today()
    async with AsyncSessionLocal() as db:
        await materialize_series(db)
        events = await crud.get_events_between(db, today, today + timedelta(days=LIST_DAYS))
    if not events:
        await cb.message.answer("Ближайших событий нет.", reply_markup=kb([btn("Новое событие", "adm:new")]))
        return
    rows = [
        [btn(f"{format_day(e.date, 'ru')} {e.time} · {e.title_ru}"[:60], f"adm:ev:{e.id}")]
        for e in events[:LIST_LIMIT]
    ]
    rows.append([btn("В меню", "adm:menu")])
    extra = f"\n(показаны первые {LIST_LIMIT})" if len(events) > LIST_LIMIT else ""
    await cb.message.answer(f"<b>События на {LIST_DAYS} дней</b>{extra}\nВыберите, чтобы изменить:",
                            parse_mode="HTML", reply_markup=kb(*rows))


async def send_event(message: types.Message, event_id: int, prefix: str = "") -> None:
    async with AsyncSessionLocal() as db:
        event = await crud.get_event_by_id(db, event_id)
    if not event:
        await message.answer("Событие не найдено (возможно, уже удалено).",
                             reply_markup=kb([btn("К списку", "adm:list")]))
        return
    note = "\n\n<i>Событие регулярной серии: правка и удаление касаются только этого дня.</i>" if event.series_id else ""
    await message.answer(
        prefix + card(event_values(event), event.id) + note, parse_mode="HTML",
        reply_markup=kb(
            [btn("Изменить", f"adm:edit:{event.id}"), btn("Удалить", f"adm:del:{event.id}")],
            [app_button("Открыть на сайте", with_query(WEB_APP_URL, event=event.id))],
            [btn("К списку", "adm:list")],
        ),
    )


@router.callback_query(F.data.regexp(r"^adm:ev:(\d+)$").as_("m"))
async def cb_event(cb: types.CallbackQuery, state: FSMContext, m: re.Match):
    await state.clear()
    await cb.answer()
    await send_event(cb.message, int(m.group(1)))


# ---------- Удаление ----------

@router.callback_query(F.data.regexp(r"^adm:del:(\d+)$").as_("m"))
async def cb_delete(cb: types.CallbackQuery, m: re.Match):
    await cb.answer()
    event_id = int(m.group(1))
    await cb.message.answer(
        "Точно удалить это событие? Оно пропадёт с сайта.",
        reply_markup=kb([btn("Да, удалить", f"adm:delok:{event_id}"), btn("Нет", f"adm:ev:{event_id}")]),
    )


@router.callback_query(F.data.regexp(r"^adm:delok:(\d+)$").as_("m"))
async def cb_delete_ok(cb: types.CallbackQuery, m: re.Match):
    await cb.answer()
    async with AsyncSessionLocal() as db:
        event = await crud.get_event_by_id(db, int(m.group(1)))
        if event:
            await crud.delete_event(db, event)
    text = "Событие удалено." if event else "Событие уже удалено."
    await cb.message.answer(text, reply_markup=kb([btn("К списку", "adm:list"), btn("В меню", "adm:menu")]))


# ---------- Редактирование ----------

@router.callback_query(F.data.regexp(r"^adm:edit:(\d+)$").as_("m"))
async def cb_edit(cb: types.CallbackQuery, m: re.Match):
    await cb.answer()
    event_id = int(m.group(1))
    rows, pair = [], []
    for f in FIELDS:
        pair.append(btn(f.label, f"adm:ef:{event_id}:{f.key}"))
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)
    rows.append([btn("Назад", f"adm:ev:{event_id}")])
    await cb.message.answer("Что изменить?", reply_markup=kb(*rows))


def prompt_markup(f: Field, allow_skip: bool, extra_cancel: str = "adm:cancel") -> InlineKeyboardMarkup:
    rows = []
    if f.choices:
        rows += [[btn(label, f"adm:pick:{value}")] for value, label in f.choices]
    if allow_skip:
        rows.append([btn("Пропустить", "adm:skip")])
    rows.append([btn("Отмена", extra_cancel)])
    return kb(*rows)


async def ask(message: types.Message, f: Field, progress: str = "", allow_skip: bool = False, current: str = "") -> None:
    text = f"<b>{progress}{f.label}</b>"
    if f.hint:
        text += f"\n{html.escape(f.hint)}"
    if current:
        text += f"\n\nСейчас: {html.escape(current)}"
    if not f.required and not f.choices:
        text += "\n\nЧтобы очистить поле, отправьте «-»."
    await message.answer(text, parse_mode="HTML", reply_markup=prompt_markup(f, allow_skip))


@router.callback_query(F.data.regexp(r"^adm:ef:(\d+):(\w+)$").as_("m"))
async def cb_edit_field(cb: types.CallbackQuery, state: FSMContext, m: re.Match):
    await cb.answer()
    event_id, key = int(m.group(1)), m.group(2)
    f = BY_KEY.get(key)
    if not f:
        return
    async with AsyncSessionLocal() as db:
        event = await crud.get_event_by_id(db, event_id)
    if not event:
        await cb.message.answer("Событие не найдено.")
        return
    await state.set_state(Form.value)
    await state.update_data(mode="edit", event_id=event_id, key=key)
    current = str(getattr(event, key) or "")
    await ask(cb.message, f, current=current)


async def apply_edit(message: types.Message, state: FSMContext, event_id: int, f: Field, value: Optional[str]) -> None:
    async with AsyncSessionLocal() as db:
        event = await crud.get_event_by_id(db, event_id)
        if not event:
            await state.clear()
            await message.answer("Событие не найдено.")
            return
        try:
            payload = EventUpdate(**{f.key: value})
        except ValidationError:
            await message.answer("Значение не подошло, попробуйте ещё раз.")
            return
        await crud.update_event(db, event, payload)
    await state.clear()
    await send_event(message, event_id, prefix="Сохранено.\n\n")


# ---------- Создание ----------

@router.callback_query(F.data == "adm:new")
async def cb_new(cb: types.CallbackQuery, state: FSMContext):
    await cb.answer()
    await state.set_state(Form.value)
    await state.update_data(mode="create", step=0, draft={})
    await ask_create_step(cb.message, 0)


async def ask_create_step(message: types.Message, step: int) -> None:
    f = FIELDS[step]
    await ask(message, f, progress=f"{step + 1}/{len(FIELDS)}. ", allow_skip=not f.required)


async def advance(message: types.Message, state: FSMContext, value: Optional[str]) -> None:
    data = await state.get_data()
    step, draft = data["step"], dict(data["draft"])
    if value is not None:
        draft[FIELDS[step].key] = value
    step += 1
    await state.update_data(step=step, draft=draft)
    if step < len(FIELDS):
        await ask_create_step(message, step)
        return
    await show_preview(message, draft)


async def show_preview(message: types.Message, draft: dict[str, Any]) -> None:
    await message.answer(
        "Проверьте событие:\n\n" + card(draft), parse_mode="HTML",
        reply_markup=kb([btn("Опубликовать", "adm:save")], [btn("Отмена", "adm:cancel")]),
    )


@router.callback_query(F.data == "adm:skip", Form.value)
async def cb_skip(cb: types.CallbackQuery, state: FSMContext):
    await cb.answer()
    if (await state.get_data()).get("mode") == "create":
        await advance(cb.message, state, None)


@router.callback_query(F.data.regexp(r"^adm:pick:(\w+)$").as_("m"), Form.value)
async def cb_pick(cb: types.CallbackQuery, state: FSMContext, m: re.Match):
    await cb.answer()
    data = await state.get_data()
    value = m.group(1)
    if value not in CATEGORY_LABELS:
        return
    if data.get("mode") == "create":
        await advance(cb.message, state, value)
    else:
        await apply_edit(cb.message, state, data["event_id"], BY_KEY[data["key"]], value)


@router.callback_query(F.data == "adm:save")
async def cb_save(cb: types.CallbackQuery, state: FSMContext):
    await cb.answer()
    data = await state.get_data()
    draft = data.get("draft")
    if data.get("mode") != "create" or not draft:
        await cb.message.answer("Нечего сохранять. Меню: /admin")
        return
    try:
        payload = EventCreate(**draft)
    except ValidationError:
        logger.warning("Invalid draft %s", draft, exc_info=True)
        await cb.message.answer("Не хватает обязательных данных. Начните заново: /admin")
        await state.clear()
        return
    async with AsyncSessionLocal() as db:
        event = await crud.create_event(db, payload)
    await state.clear()
    await send_event(cb.message, event.id, prefix="Событие опубликовано.\n\n")


# ---------- Ввод текста (общий для создания и правки) ----------

@router.message(Form.value, F.text, ~F.text.startswith("/"))
async def on_text(message: types.Message, state: FSMContext):
    data = await state.get_data()
    creating = data.get("mode") == "create"
    f = FIELDS[data["step"]] if creating else BY_KEY[data["key"]]

    if f.choices:
        await message.answer("Выберите вариант кнопкой выше.")
        return

    raw = message.text
    if not f.required and raw.strip() in CLEAR_WORDS:
        value: Optional[str] = None if f.nullable else ""
        if creating:
            await advance(message, state, None)
        else:
            await apply_edit(message, state, data["event_id"], f, value)
        return

    try:
        value = f.parse(raw)
    except ValueError as exc:
        await message.answer(f"{exc}")
        return
    if f.required and not value:
        await message.answer("Это поле обязательно.")
        return

    if creating:
        await advance(message, state, value)
    else:
        await apply_edit(message, state, data["event_id"], f, value)


# Для всех остальных /admin отвечает отказом. Роутер подключается ПОСЛЕ `router`:
# админов перехватывает он, сюда доходят только не-админы.
denied_router = Router(name="admin-denied")


@denied_router.message(Command("admin"))
async def cmd_admin_denied(message: types.Message):
    await message.answer("Доступ к панели администратора ограничен.")
