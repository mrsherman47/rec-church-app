"""Telegram-бот: для пользователей — приветствие и кнопка запуска мини-приложения.

Управление событиями для админов живёт в app/admin.py (команда /admin).
"""
import html
import logging
import re
from datetime import date
from typing import Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from aiogram import Bot, Dispatcher, F, types
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (
    BotCommand, BotCommandScopeChat, InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, MenuButtonWebApp,
    ReplyKeyboardMarkup, WebAppInfo,
)

from .auth import is_admin_id
from .config import ADMIN_TELEGRAM_IDS, BOT_TOKEN, WEB_APP_URL

logger = logging.getLogger(__name__)

bot: Optional[Bot] = None
dp: Dispatcher = Dispatcher()

if BOT_TOKEN:
    bot = Bot(token=BOT_TOKEN)

TEXTS = {
    "ru": {
        "friend": "друг",
        "greeting": (
            "Здравствуйте, {name}!\n\n"
            "<b>Церковь «Примирение» (Reconciliation Church)</b>\n"
            "Место, где каждый может примириться с Богом, найти духовную поддержку и раскрыть своё призвание.\n\n"
            "<b>Для гостей</b>\n"
            "Адрес: Газеты Правда, 11, Отель IBB, Зал «Европа»\n"
            "Встречи: Воскресенье в 11:00 (кофе с 10:45)\n"
            "Перевод на английский и испанский: синхронный, через наушники\n"
            "Kids Church: программа для детей от 3 до 12 лет\n\n"
            "Расписание событий, гид для гостей и ответы на частые вопросы — в приложении.\n"
            "Нажмите кнопку ниже, чтобы открыть его."
        ),
        "open_app": "Открыть приложение",
        "open_event": "Открыть событие",
        "switch_lang": "English",
        "switch_to": "en",
        "weekdays": ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"],
        },
        "en": {
        "friend": "friend",
        "greeting": (
            "Hello, {name}!\n\n"
            "<b>Reconciliation Church</b>\n"
            "A place where everyone can reconcile with God, find spiritual support and discover their calling.\n\n"
            "<b>For guests</b>\n"
            "Address: Gazety Pravda 11, IBB Hotel, Europe Hall\n"
            "Service: Sunday at 11:00 (coffee from 10:45)\n"
            "Translation into English and Spanish: simultaneous, through headphones\n"
            "Kids Church: a program for children aged 3 to 12\n\n"
            "The event schedule, the guest guide and answers to frequently asked questions are in the app.\n"
            "Tap the button below to open it."
        ),
        "open_app": "Open the app",
        "open_event": "Open the event",
        "switch_lang": "Русский",
        "switch_to": "ru",
        "weekdays": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
    },
}

COMMANDS = {
    "ru": [("start", "Открыть приложение"), ("language", "Сменить язык")],
    "en": [("start", "Open the app"), ("language", "Change language")],
}


ADMIN_BUTTON_TEXT = "Режим администратора"


def admin_keyboard() -> ReplyKeyboardMarkup:
    """Постоянная кнопка под полем ввода (только для админов): открывает меню управления."""
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=ADMIN_BUTTON_TEXT)]],
        resize_keyboard=True,
        is_persistent=True,
    )


def user_lang(user: Optional[types.User]) -> str:
    return "en" if user and (user.language_code or "").startswith("en") else "ru"


def with_query(url: str, **params) -> str:
    parts = urlsplit(url)
    query = parse_qsl(parts.query) + [(k, str(v)) for k, v in params.items()]
    return urlunsplit(parts._replace(query=urlencode(query)))


def app_button(text: str, url: str) -> InlineKeyboardButton:
    # Telegram only accepts https:// for Web Apps; fall back to a plain link in local dev.
    if url.startswith("https://"):
        return InlineKeyboardButton(text=text, web_app=WebAppInfo(url=url))
    return InlineKeyboardButton(text=text, url=url)


def keyboard(*buttons: InlineKeyboardButton) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[b] for b in buttons])


def format_day(date_str: str, lang: str) -> str:
    day = date.fromisoformat(date_str)
    return f"{TEXTS[lang]['weekdays'][day.weekday()]}, {day.strftime('%d.%m')}"


async def send_safe(target_bot: Bot, chat_id: int, text: str, markup: Optional[InlineKeyboardMarkup] = None) -> None:
    """Send HTML text; if Telegram rejects the keyboard (e.g. a localhost URL), resend without it."""
    try:
        await target_bot.send_message(chat_id, text, parse_mode="HTML", reply_markup=markup)
    except TelegramBadRequest:
        if markup is None:
            raise
        logger.warning("Telegram rejected the inline keyboard; sending without it", exc_info=True)
        await target_bot.send_message(chat_id, text, parse_mode="HTML")


def welcome(lang: str, name: str, event_id: Optional[str] = None) -> tuple[str, InlineKeyboardMarkup]:
    """Приветствие и клавиатура на нужном языке: открыть приложение + переключатель языка."""
    t = TEXTS[lang]
    if event_id:
        open_btn = app_button(t["open_event"], with_query(WEB_APP_URL, event=event_id))
    else:
        open_btn = app_button(t["open_app"], WEB_APP_URL)
    suffix = f":{event_id}" if event_id else ""
    switch_btn = InlineKeyboardButton(text=t["switch_lang"], callback_data=f"lang:{t['switch_to']}{suffix}")
    return t["greeting"].format(name=name), InlineKeyboardMarkup(inline_keyboard=[[open_btn], [switch_btn]])


def display_name(user: Optional[types.User], lang: str) -> str:
    return html.escape(user.first_name) if user else TEXTS[lang]["friend"]


@dp.message(CommandStart())
async def handle_start(message: types.Message, command: CommandObject):
    lang = user_lang(message.from_user)
    # Глубокая ссылка t.me/<bot>?start=event_<id> открывает приложение сразу на нужном событии.
    match = re.fullmatch(r"event_(\d+)", command.args or "")
    text, markup = welcome(lang, display_name(message.from_user, lang), match.group(1) if match else None)
    await send_safe(message.bot, message.chat.id, text, markup)
    # Админам добавляем кнопку «Режим администратора» под полем ввода (Telegram ставит её отдельным сообщением).
    if message.from_user and is_admin_id(message.from_user.id):
        await message.answer("Кнопка «Режим администратора» добавлена внизу экрана.", reply_markup=admin_keyboard())


@dp.message(Command("language"))
async def handle_language(message: types.Message):
    """Показывает приветствие на другом языке (по умолчанию язык берётся из настроек Telegram)."""
    other = "en" if user_lang(message.from_user) == "ru" else "ru"
    text, markup = welcome(other, display_name(message.from_user, other))
    await send_safe(message.bot, message.chat.id, text, markup)


@dp.callback_query(F.data.regexp(r"^lang:(ru|en)(?::(\d+))?$").as_("m"))
async def handle_lang_switch(cb: types.CallbackQuery, m: re.Match):
    lang, event_id = m.group(1), m.group(2)
    await cb.answer()
    if not cb.message:
        return
    text, markup = welcome(lang, display_name(cb.from_user, lang), event_id)
    try:
        await cb.message.edit_text(text, parse_mode="HTML", reply_markup=markup)
    except TelegramBadRequest:
        pass  # то же сообщение или кнопка Web App недоступна (не https): нечего менять


async def setup_bot(target_bot: Bot) -> None:
    """Registers the command list and the chat menu button; failures are logged, never fatal."""
    try:
        for lang, commands in COMMANDS.items():
            await target_bot.set_my_commands(
                [BotCommand(command=c, description=d) for c, d in commands],
                language_code=None if lang == "ru" else lang,
            )
        # Админам дополнительно показываем /admin в меню команд.
        for admin_id in ADMIN_TELEGRAM_IDS:
            if is_admin_id(admin_id):
                await target_bot.set_my_commands(
                    [BotCommand(command=c, description=d) for c, d in COMMANDS["ru"]]
                    + [BotCommand(command="admin", description="Управление событиями")],
                    scope=BotCommandScopeChat(chat_id=admin_id),
                )
    except TelegramAPIError:
        logger.exception("Failed to set bot commands")

    if not WEB_APP_URL.startswith("https://"):
        logger.warning("WEB_APP_URL is not https (%s); skipping the Web App menu button", WEB_APP_URL)
        return
    try:
        await target_bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(text="Открыть", web_app=WebAppInfo(url=WEB_APP_URL))
        )
    except TelegramAPIError:
        logger.exception("Failed to set the chat menu button")
