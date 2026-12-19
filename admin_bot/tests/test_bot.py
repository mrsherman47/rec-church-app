from datetime import datetime

from aiogram.methods import SendMessage
from aiogram.types import Chat, Message, Update, User

from app.bot import app_button, dp, format_day, with_query


def test_helpers():
    assert with_query("https://app.example/?a=1", event=5) == "https://app.example/?a=1&event=5"
    assert app_button("x", "https://app.example").web_app.url == "https://app.example"
    plain = app_button("x", "http://localhost:5173")
    assert plain.web_app is None and plain.url == "http://localhost:5173"
    assert format_day("2030-01-06", "ru") == "Вс, 06.01"
    assert format_day("2030-01-06", "en") == "Sun, 06.01"


async def test_start_replies_with_open_and_language_buttons(monkeypatch):
    from app import auth

    monkeypatch.setattr(auth, "ADMIN_TELEGRAM_IDS", [999])  # пользователь 5 не админ
    from aiogram import Bot
    from aiogram.client.session.base import BaseSession

    sent = []

    class Session(BaseSession):
        async def close(self): ...
        async def stream_content(self, *a, **kw): ...

        async def make_request(self, bot, method, timeout=None):
            sent.append(method)
            return Message(message_id=1, date=datetime.now(), chat=Chat(id=1, type="private"))

    bot = Bot(token="1:test", session=Session())
    msg = Message(message_id=1, date=datetime.now(), text="/start", chat=Chat(id=1, type="private"),
                  from_user=User(id=5, is_bot=False, first_name="Аня"),
                  entities=[{"type": "bot_command", "offset": 0, "length": 6}])
    await dp.feed_update(bot, Update(update_id=1, message=msg))

    assert len(sent) == 1 and isinstance(sent[0], SendMessage)
    assert "Аня" in sent[0].text
    rows = sent[0].reply_markup.inline_keyboard
    assert [r[0].text for r in rows] == ["Открыть приложение", "English"]


async def test_language_switch_and_no_emoji():
    import re
    from aiogram import Bot
    from aiogram.client.session.base import BaseSession
    from aiogram.methods import EditMessageText
    from aiogram.types import CallbackQuery

    sent = []

    class Session(BaseSession):
        async def close(self): ...
        async def stream_content(self, *a, **kw): ...

        async def make_request(self, bot, method, timeout=None):
            sent.append(method)
            return True

    bot = Bot(token="1:test", session=Session())
    user = User(id=5, is_bot=False, first_name="Аня", language_code="ru")
    msg = Message(message_id=1, date=datetime.now(), chat=Chat(id=1, type="private"), text="x")
    cb = CallbackQuery(id="1", chat_instance="x", data="lang:en", message=msg, from_user=user)
    await dp.feed_update(bot, Update(update_id=1, callback_query=cb))

    edit = next(m for m in sent if isinstance(m, EditMessageText))
    assert "Reconciliation Church" in edit.text and "Hello, Аня" in edit.text
    buttons = [b for row in edit.reply_markup.inline_keyboard for b in row]
    assert buttons[-1].text == "Русский" and buttons[-1].callback_data == "lang:ru"
    emoji = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]")
    assert not emoji.search(edit.text + "".join(b.text for b in buttons))
