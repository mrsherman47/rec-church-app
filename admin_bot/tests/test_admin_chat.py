"""Диалог админа с ботом: создание, правка, удаление события и отказ не-админам."""
from datetime import datetime

import pytest
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import AnswerCallbackQuery, SendMessage
from aiogram.types import CallbackQuery, Chat, Message, Update, User
from sqlalchemy import select

from app import auth
from app.admin import parse_date, parse_time, parse_url
from app.main import dp
from app.models import Event

ADMIN, STRANGER = 111, 222


class FakeSession(BaseSession):
    def __init__(self):
        super().__init__()
        self.sent: list[str] = []

    async def close(self): ...
    async def stream_content(self, *a, **kw): ...

    async def make_request(self, bot, method, timeout=None):
        if isinstance(method, SendMessage):
            self.sent.append(method.text)
            return Message(message_id=len(self.sent), date=datetime.now(), chat=Chat(id=method.chat_id, type="private"),
                           text=method.text)
        return True


@pytest.fixture
def tg(monkeypatch):
    monkeypatch.setattr(auth, "ADMIN_TELEGRAM_IDS", [ADMIN])
    session = FakeSession()
    bot = Bot(token="1:test", session=session)
    counter = iter(range(1, 10_000))

    class Client:
        sent = session.sent

        async def say(self, user_id, text):
            msg = Message(message_id=next(counter), date=datetime.now(), text=text,
                          chat=Chat(id=user_id, type="private"), from_user=User(id=user_id, is_bot=False, first_name="T"))
            await dp.feed_update(bot, Update(update_id=next(counter), message=msg))

        async def press(self, user_id, data):
            msg = Message(message_id=next(counter), date=datetime.now(), chat=Chat(id=user_id, type="private"))
            cb = CallbackQuery(id=str(next(counter)), chat_instance="x", data=data, message=msg,
                               from_user=User(id=user_id, is_bot=False, first_name="T"))
            await dp.feed_update(bot, Update(update_id=next(counter), callback_query=cb))

    return Client()


def test_parsers():
    assert parse_date("25.12.2030") == "2030-12-25"
    assert parse_date("2030-01-05") == "2030-01-05"
    assert parse_time("9:05") == "09:05"
    assert parse_time("18.30") == "18:30"
    for bad, fn in (("31.02.2030", parse_date), ("25:00", parse_time), ("ftp://x", parse_url), ("site.ru", parse_url)):
        with pytest.raises(ValueError):
            fn(bad)


async def test_non_admin_is_denied(tg):
    await tg.say(STRANGER, "/admin")
    assert tg.sent == ["Доступ к панели администратора ограничен."]
    await tg.press(STRANGER, "adm:new")
    assert len(tg.sent) == 1  # callback от не-админа молча игнорируется


async def test_create_edit_delete(tg, db):
    await tg.say(ADMIN, "/admin")
    assert "Управление" in tg.sent[-1]

    await tg.press(ADMIN, "adm:new")
    await tg.say(ADMIN, "Молодёжная встреча")
    await tg.press(ADMIN, "adm:pick:youth")
    await tg.say(ADMIN, "32.13.2030")           # неверная дата — бот переспрашивает
    assert "Не понял дату" in tg.sent[-1]
    await tg.say(ADMIN, "25.12.2030")
    await tg.say(ADMIN, "18:30")
    await tg.say(ADMIN, "Главный зал")
    for _ in range(9):                           # остальные поля — пропуск
        await tg.press(ADMIN, "adm:skip")
    assert "Проверьте событие" in tg.sent[-1]

    await tg.press(ADMIN, "adm:save")
    event = (await db.execute(select(Event).where(Event.title_ru == "Молодёжная встреча"))).scalar_one()
    assert (event.date, event.time, event.category, event.location_ru) == ("2030-12-25", "18:30", "youth", "Главный зал")

    await tg.press(ADMIN, f"adm:ef:{event.id}:time")
    await tg.say(ADMIN, "19:00")
    await tg.press(ADMIN, f"adm:ef:{event.id}:speaker")
    await tg.say(ADMIN, "Иван")
    await db.refresh(event)
    assert (event.time, event.speaker) == ("19:00", "Иван")

    await tg.press(ADMIN, f"adm:ef:{event.id}:speaker")
    await tg.say(ADMIN, "-")
    await db.refresh(event)
    assert event.speaker is None

    event_id = event.id
    await tg.press(ADMIN, f"adm:delok:{event_id}")
    db.expire_all()
    assert (await db.execute(select(Event).where(Event.id == event_id))).scalar_one_or_none() is None


async def test_admin_gets_persistent_button_and_it_opens_menu(tg):
    from aiogram.types import ReplyKeyboardMarkup
    sent_markups = []
    orig = FakeSession.make_request

    async def spy(self, bot, method, timeout=None):
        if isinstance(method, SendMessage):
            sent_markups.append(method.reply_markup)
        return await orig(self, bot, method, timeout)

    FakeSession.make_request = spy
    try:
        await tg.say(ADMIN, "/start")
        assert isinstance(sent_markups[-1], ReplyKeyboardMarkup)
        assert sent_markups[-1].keyboard[0][0].text == "Режим администратора"

        n = len(tg.sent)
        await tg.say(ADMIN, "Режим администратора")
        assert len(tg.sent) == n + 1 and "Управление" in tg.sent[-1]

        # нажатие кнопки посреди диалога создания события прерывает диалог, а не становится названием
        await tg.press(ADMIN, "adm:new")
        await tg.say(ADMIN, "Режим администратора")
        assert "Управление" in tg.sent[-1]

        before = len(tg.sent)
        await tg.say(STRANGER, "/start")
        assert len(tg.sent) == before + 1  # обычный пользователь: только приветствие, без кнопки админа
        assert not isinstance(sent_markups[-1], ReplyKeyboardMarkup)
        await tg.say(STRANGER, "Режим администратора")
        assert len(tg.sent) == before + 1  # от не-админа текст молча игнорируется
    finally:
        FakeSession.make_request = orig
