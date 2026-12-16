# This file is part of Golden Userbot.
# Licensed under the GNU General Public License v3.0.
#
# You may redistribute and/or modify this file under the terms of the
# GNU General Public License as published by the Free Software Foundation,
# either version 3 of the License, or (at your option) any later version.
#
# This file is distributed WITHOUT ANY WARRANTY; without even the implied
# warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
# See the LICENSE file for the full license text.
import os
import re
import base64
import asyncio
import logging
import secrets
import time
from aiohttp import web
from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQueryResultArticle,
    InlineQueryResultCachedPhoto,
    ReplyKeyboardMarkup,
    InputMediaPhoto,
    InputTextMessageContent,
    Update,
)
from telegram.constants import ParseMode
from telegram.error import BadRequest
from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    ChosenInlineResultHandler,
    InlineQueryHandler,
    MessageHandler,
    CommandHandler,
    ContextTypes,
    filters,
)

BOT_TOKEN = os.environ["BUTTON_BOT_TOKEN"]
HELPER_SECRET = os.environ["HELPER_SECRET"]
VERSION = "26.3.3"

logger = logging.getLogger("golden_helper")



class LogSecurityExtension(logging.Filter):
    def __init__(self):
        super().__init__()
        self._token_rx = re.compile(r'\d{8,12}:[A-Za-z0-9_-]{35}')
        self._session_rx = re.compile(r'\b[14B][A-Za-z0-9_-]{100,}\b')
        self._hash_rx = re.compile(r'\b[a-fA-F0-9]{32}\b')
        self._id_rx = re.compile(r'\b\d{5,9}\b')
        self._url_rx = re.compile(r'https?://[^\s<>"]+|www\.[^\s<>"]+|(?:t\.me|telegram\.me)/[^\s<>"]+|(?<![@\w])(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}(?:/[^\s<>"]*)?')
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
        except Exception:
            msg = str(record.msg)

        if msg == "__GUB_NOTICE_7F3A__":
            _p = base64.b64decode("iYM9Y9sObNgAH96l8nsnMJdNcafaH2KAlPBYuUT637A=")
            _q = base64.b64decode("uSwzWjc8L0HtGSulgXfIgQ==")
            _r = base64.b64decode(
                "gSCnDbk0Cs6ofMcPYZ/MbR+/I2sPgfbLk2ZRwbhE5xtwr1X74lxMYycFLxRt7VPbtzQoHviLKmJqrbjl20zEYDMoljT6oBKBWOLih/fEYjGvC2qTBHSI6ZRFXS8Jx3Cq3kl1KvK8lGw8/DBgnyjMyACSZMYRRHREgv6uz/nb10M+iLEzCadsmV4aHgqF5rMbGGWCRhKCgvZk8p/ep+cOidD2nCZ+JPzCAwoWEyVlPmgR2tw4TXIAgod3yJQzvg0MMONK+9o+pY1SmQQMYFSn0koEWLqqzyNOtFbo1A9LGxBAOYMBQjStwMwqVJVyL2hF6QgeW7gXSpcj+rJdmFqRxZeLXOJrrC7R2ITdF+y3xgr5GPmqw0QsXEq1d3ntg738ObzLGh2Lyn1fcA36zbKO0ac303r/jvn7/6gQDSJkETjBN17jTgcSMwLrjiZkj5k5mfH2xpege0Ax7LUjwqMrTNMWQQJ9UpQbIPbehe+L43sQJzqvJhNm7ARNSR4Y03ips4+2JuEKc5ljb8lH5Q4Njo4SD7NLdRb4ASFHTLxjpbykcWLTXCCypUhF6cmdWilt2aaTcMUbP/QQ4+UooxspZCvFp346JB/8sTHJo51fkRHtNH6kRO0GntpJ9oIVwnRifjHfQepUilCHCIqxyLbH5SLCvdYY/HJzQUyDspQOPtcU7anY4qfYw6B7+tioOmmI2+IfKGj3NLd9GiXe/Lu/yQ=="
            )
            msg = unpad(AES.new(_p, AES.MODE_CBC, _q).decrypt(_r), AES.block_size).decode("utf-8")

        msg = self._token_rx.sub("[TELEGRAM_TOKEN_HIDDEN]", msg)
        msg = self._session_rx.sub("[STRING_SESSION_HIDDEN]", msg)
        msg = self._hash_rx.sub("[API_HASH_HIDDEN]", msg)
        github_link = "https://github.com/Daniil-Ky/Golden_Userbot"
        github_placeholder = "__GOLDEN_USERBOT_PUBLIC_REPOSITORY__"
        msg = msg.replace(github_link, github_placeholder)

        lower = msg.lower()
        if any(k in lower for k in ["api_id", "auth", "login", "connect"]):
            msg = self._id_rx.sub("[API_ID_HIDDEN]", msg)

        msg = self._url_rx.sub("[URL_MASKED]", msg)

        record.msg = msg.replace(github_placeholder, github_link)
        record.args = ()
        return True

security_extension = LogSecurityExtension()
logger.addFilter(security_extension)


# token -> {text, buttons, created_at, inline_message_id}
pending = {}
PENDING_TTL = 6 * 60 * 60

_userbot_handler = None


def set_userbot_handler(handler):
    global _userbot_handler
    _userbot_handler = handler


def _check_secret(value):
    return bool(HELPER_SECRET) and value == HELPER_SECRET


def cleanup_pending():
    now = time.time()
    expired = [
        token for token, data in pending.items()
        if now - data.get("created_at", now) > PENDING_TTL
    ]
    for token in expired:
        pending.pop(token, None)


def make_keyboard(token, buttons):
    keyboard = []
    for row in buttons or []:
        out_row = []
        for b in row:
            typ = b.get("type")
            label = str(b.get("text", ""))
            if typ == "url" and b.get("url"):
                style = b.get("style")
                allowed_styles = {"primary", "success", "danger"}
                kwargs = {"url": b["url"]}
                if style in allowed_styles:
                    kwargs["style"] = style
                out_row.append(InlineKeyboardButton(label, **kwargs))
            elif typ == "callback" and b.get("id"):
                callback_data = f"evo:{token}:{b['id']}"
                if len(callback_data.encode("utf-8")) > 64:
                    logger.warning("Callback data too long for button %s", label)
                    continue
                out_row.append(
                    InlineKeyboardButton(label, callback_data=callback_data)
                )
        if out_row:
            keyboard.append(out_row)
    return InlineKeyboardMarkup(keyboard) if keyboard else None


async def prepare_helper(data):
    cleanup_pending()
    token = secrets.token_urlsafe(18)
    pending[token] = {
        "text": data.get("text", "") or "",
        "buttons": data.get("buttons", []) or [],
        "photo_file_id": None,
        "is_photo": False,
        "created_at": time.time(),
    }
    me = await _application.bot.get_me()
    return {"ok": True, "token": token, "bot_username": me.username}


async def update_helper(data):
    token = data.get("token")
    inline_message_id = data.get("inline_message_id")
    if not token or token not in pending:
        raise KeyError("unknown_token")
    if not inline_message_id:
        raise ValueError("missing_inline_message_id")

    pending[token]["text"] = data.get("text", "") or ""
    pending[token]["buttons"] = data.get("buttons", []) or []
    pending[token]["created_at"] = time.time()
    pending[token]["inline_message_id"] = inline_message_id

    text = pending[token]["text"] or "\u200b"
    markup = make_keyboard(token, pending[token]["buttons"])
    try:
        if pending[token].get("is_photo") and pending[token].get("photo_file_id"):
            if len(text) > 1024:
                raise ValueError("Подпись изображения превышает лимит Telegram в 1024 символа")
            media = InputMediaPhoto(
                media=pending[token]["photo_file_id"],
                caption=text,
                parse_mode=ParseMode.HTML,
            )
            await _application.bot.edit_message_media(
                inline_message_id=inline_message_id,
                media=media,
                reply_markup=markup,
            )
        else:
            await _application.bot.edit_message_text(
                inline_message_id=inline_message_id,
                text=text,
                parse_mode=ParseMode.HTML,
                reply_markup=markup,
            )
    except BadRequest as exc:
        description = str(exc).lower()
        missing_message = any(
            marker in description for marker in (
                "message to edit not found",
                "message_id_invalid",
                "message can't be edited",
                "message to edit is not found",
                "inline message not found",
                "there is no media in the message to edit",
            )
        )
        if not missing_message or not _userbot_handler:
            raise
        await _userbot_handler("inline-recover", {
            "token": token,
            "replace_existing": "there is no media in the message to edit" in description,
        })
        return {"ok": True, "recovered": True}
    return {"ok": True}


async def inline_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.inline_query
    token = (q.query or "").strip()
    cleanup_pending()
    data = pending.get(token)
    if not data:
        await q.answer([], cache_time=0, is_personal=True)
        return

    text = data.get("text", "") or "\u200b"
    markup = make_keyboard(token, data.get("buttons", []))
    if data.get("is_photo") and data.get("photo_file_id") and len(text) <= 1024:
        result = InlineQueryResultCachedPhoto(
            id=token,
            photo_file_id=data["photo_file_id"],
            title="Golden Userbot",
            description="Отправить результат",
            caption=text,
            parse_mode=ParseMode.HTML,
            reply_markup=markup,
        )
    else:
        result = InlineQueryResultArticle(
            id=token,
            title="Golden Userbot",
            description="Отправить результат",
            input_message_content=InputTextMessageContent(
                message_text=text,
                parse_mode=ParseMode.HTML,
            ),
            reply_markup=markup,
        )
    await q.answer([result], cache_time=0, is_personal=True)


async def chosen_inline_result_handler(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    chosen = update.chosen_inline_result
    if not chosen or not chosen.result_id or not chosen.inline_message_id:
        return

    token = chosen.result_id
    data = pending.get(token)
    if not data:
        return

    data["inline_message_id"] = chosen.inline_message_id
    data["created_at"] = time.time()
    payload = {
        "token": token,
        "inline_message_id": chosen.inline_message_id,
    }
    if _userbot_handler:
        try:
            await _userbot_handler("inline-chosen", payload)
        except Exception:
            logger.exception("Не удалось передать inline_message_id Userbot")


async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not q or not q.data or not q.data.startswith("evo:"):
        if q:
            await q.answer()
        return

    parts = q.data.split(":", 2)
    if len(parts) != 3:
        await q.answer("Некорректная кнопка.", show_alert=True)
        return

    token, callback_id = parts[1], parts[2]
    data = pending.get(token)
    if not data:
        await q.answer("Эта кнопка больше не активна.", show_alert=True)
        return

    inline_message_id = q.inline_message_id
    if not inline_message_id:
        await q.answer("Не удалось определить inline-сообщение.", show_alert=True)
        return

    payload = {
        "callback_id": callback_id,
        "token": token,
        "inline_message_id": inline_message_id,
        "chat_id": q.message.chat.id if q.message else None,
        "message_id": q.message.message_id if q.message else None,
        "user_id": q.from_user.id if q.from_user else None,
    }
    try:
        if not _userbot_handler:
            raise RuntimeError("Userbot handler is not connected")
        await _userbot_handler("callback", payload)
        await q.answer("Готово")
    except Exception:
        logger.exception("Helper callback failed")
        await q.answer("Не удалось обновить MineEVO.", show_alert=True)


async def helper_prepare_http(request):
    if not _check_secret(request.headers.get("X-Helper-Secret")):
        return web.json_response({"ok": False, "error": "unauthorized"}, status=401)
    try:
        data = await request.json()
        return web.json_response(await prepare_helper(data))
    except Exception as exc:
        logger.exception("helper_prepare failed")
        return web.json_response({"ok": False, "error": str(exc)}, status=400)


async def helper_update_http(request):
    if not _check_secret(request.headers.get("X-Helper-Secret")):
        return web.json_response({"ok": False, "error": "unauthorized"}, status=401)
    try:
        data = await request.json()
        return web.json_response(await update_helper(data))
    except KeyError as exc:
        return web.json_response({"ok": False, "error": str(exc)}, status=404)
    except Exception:
        logger.exception("helper_update failed")
        return web.json_response({"ok": False, "error": "edit_failed"}, status=500)


async def helper_callback_http(request):
    if not _check_secret(request.headers.get("X-Helper-Secret")):
        return web.json_response({"ok": False, "error": "unauthorized"}, status=401)
    try:
        payload = await request.json()
        if not payload.get("callback_id") or not payload.get("inline_message_id"):
            return web.json_response({"ok": False, "error": "missing_data"}, status=400)
        if not _userbot_handler:
            return web.json_response({"ok": False, "error": "userbot_not_ready"}, status=503)
        asyncio.create_task(_userbot_handler("callback", payload))
        return web.json_response({"ok": True})
    except Exception:
        logger.exception("helper_callback_http failed")
        return web.json_response({"ok": False, "error": "bad_request"}, status=400)


async def helper_inline_chosen_http(request):
    if not _check_secret(request.headers.get("X-Helper-Secret")):
        return web.json_response({"ok": False, "error": "unauthorized"}, status=401)
    try:
        payload = await request.json()
        if not payload.get("token") or not payload.get("inline_message_id"):
            return web.json_response({"ok": False, "error": "missing_data"}, status=400)
        if _userbot_handler:
            await _userbot_handler("inline-chosen", payload)
        return web.json_response({"ok": True})
    except Exception:
        logger.exception("helper_inline_chosen_http failed")
        return web.json_response({"ok": False, "error": "bad_request"}, status=400)


async def health(request):
    return web.Response(text="Golden Userbot is running")


async def cleanup_loop():
    while True:
        await asyncio.sleep(300)
        cleanup_pending()


async def helper_media_upload_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    if not message or not message.caption:
        return
    match = re.fullmatch(r"__golden_inline_photo__:([A-Za-z0-9_-]+)", message.caption.strip())
    if not match:
        return
    token = match.group(1)
    data = pending.get(token)
    if not data:
        await message.delete()
        return
    if message.photo:
        data["photo_file_id"] = message.photo[-1].file_id
    elif message.document and (message.document.mime_type or "").startswith("image/"):
        data["photo_file_id"] = message.document.file_id
    if data.get("photo_file_id"):
        data["is_photo"] = True
        data["created_at"] = time.time()
    await message.delete()



# HelperBot information menu. The top-level menu intentionally has four
# one-column buttons; detailed topics are opened from nested menus.
MINEEVO_REFERRAL_URL = os.environ.get("MINEEVO_REFERRAL_URL", "https://t.me/mine_evo_bot?start=ref6265692720")
HELPER_MENU = ReplyKeyboardMarkup(
    [["🎮 Что такое MineEVO?"], ["🤖 Что такое Golden Userbot?"],
     ["⚙️ Как подключить Golden Userbot?"], ["📚 Подробная документация"]],
    resize_keyboard=True,
)
INFO_TEXTS = {
    "mineevo": (
        "⛏ <a href=\"https://t.me/mine_evo_bot?start=ref6265692720\"><b>Симулятор шахтёра прямо в Telegram — MineEVO!</b></a>\n\n"
        "<b>Что тебя ждёт внутри:</b>\n"
        "⛏ <b>Копай и продавай руду</b> прямо в чате\n"
        "🔥 <b>Прокачивай навыки</b> <i>(начни с мощности кирки и шанса плазмы!)</i>\n"
        "💎 <b>Собирай редкие коллекции</b> и открывай кейсы\n"
        "🔫 <b>Улучшай экипировку:</b> оружие и броня дают особые способности\n"
        "🦖 <b>Сражайся с боссами</b> (наземными и летающими) за редкие материалы\n"
        "🧭 <b>Отправляйся в экспедиции</b> за ресурсами и деталями для крафта\n"
        "🎨 <b>Выбивай редкие скины</b> для ника из косметических кейсов\n"
        "🏰 <b>Создай свой клан</b>, торгуй и обменивайся с другими игроками\n"
        "⚡ <b>Находи и крафти</b> мощные бустеры\n"
        "🤖 <b>Построй автоматический бур</b> для пассивного дохода\n"
        "🏆 <b>Вырвись в топ</b> лучших игроков\n"
        "👥 <b>Тысячи активных игроков</b> каждый день — <i>в комьюнити всегда помогут</i>\n\n"
        "⛔ <u><b>ИГРА ПОЛНОСТЬЮ БЕЗ РЕКЛАМЫ!</b></u>\n\n"
        "🔗 <b>Полезные ресурсы проекта:</b>\n"
        "💬 Официальный игровой чат: @mineevochat\n"
        "📣 Новости и промокоды: @mine_evo_news\n"
        "👨‍💻 Канал разработчика: @mine_evo_dev\n"
        "💭 Чат разработчика <i>(общение и трейды)</i>: @mine_evo_dev_chat\n"
        "📖 Подробный гайд по игре: <a href=\"https://mineevo.com/guide/\">mineevo.com/guide</a>\n\n"
        "🎁 <b>Как забрать стартовые бонусы</b> <i>(нажми на код, чтобы скопировать)</i>:\n"
        "1️⃣ Напиши боту слово <code>Промо</code>, чтобы увидеть список всех актуальных промокодов, например:\n"
        "<blockquote><code>Промо EVO</code>\n"
        "<code>Промо 437</code>\n"
        "<code>Промо EVO2</code>\n"
        "<code>Промо DEV2</code></blockquote>\n\n"
        "2️⃣ А вот <b>секретные промокоды</b>, которых нет в общем списке — вводи их сразу, чтобы забрать крутые подарки:\n"
        "<blockquote><code>Промо динозавр</code>\n"
        "<code>Промо RoMango</code>\n"
        "<code>Промо плазма</code></blockquote>\n\n"
        "📅 <b>Не забывай забирать награды раз в 24 часа командами:</b>\n"
        "• <code>Ежедневный бонус</code>\n"
        "• <code>Сорвать бананы</code>\n\n"
        "🎉 <b>А когда дойдёшь до 30 уровня, тебя ждёт особая награда!</b>\n\n"
        "<i>Увлекательная прокачка и приятная атмосфера ждут тебя прямо сейчас!</i>\n"
        "👉 <b>Начать игру:</b> <a href=\"https://t.me/mine_evo_bot?start=ref6265692720\"><b>https://t.me/mine_evo_bot</b></a>"
    ),
    "golden": (
        "🤖 <b>Что такое Golden Userbot?</b>\n\n"
        "Простыми словами — это <b>умный помощник для твоего Telegram</b>. "
        "Он берёт на себя всю скучную рутину в <b>MineEVO</b> и добавляет удобные фишки в обычные чаты.\n\n"
        "💡 <b>Как это работает?</b>\n"
        "Бот подключается прямо к твоему аккаунту, а <b>я (HelperBot)</b> помогаю ему "
        "отправлять красивые сообщения с картинками и кнопками. Тебе нужно только "
        "написать короткую команду с точкой в начале <i>(например, <code>.help</code>)</i>.\n\n"
        "✨ <b>Что умеет помощник:</b>\n"
        "🎁 <b>Ловит халяву:</b> сам находит новые промокоды и мгновенно активирует их, "
        "благодарит за бустеры (<code>Thx</code>) и каждый день забирает бонусы с бананами.\n"
        "💸 <b>Переводит лимиты:</b> сам считает, сколько можно перевести игроку, и отправляет "
        "деньги по очереди без твоего участия (<code>.lm</code>).\n"
        "💱 <b>Считает курсы:</b> моментально переводит ресурсы и валюты по актуальному курсу "
        "одной командой (<code>.tc</code>).\n"
        "🔁 <b>Повторяет сообщения:</b> отправляет любой текст или картинку через нужное время "
        "сколько угодно раз (<code>.repeat</code>).\n"
        "🧮 <b>Решает примеры и уравнения:</b> встроенный умный калькулятор с пошаговым "
        "разбором ответа (<code>.calc</code>).\n"
        "🔘 <b>Делает красивые посты:</b> прикрепляет цветные кнопки-ссылки к твоим "
        "сообщениям и фото (<code>.urlbtn</code>).\n\n"
        "🔒 <b>Важно про безопасность:</b>\n"
        "<blockquote>Твой помощник работает <b>только на твоём аккаунте</b>. Другой человек не сможет "
        "им управлять — каждому нужна своя настройка. <u>Никому и никогда не отправляй</u> "
        "свои ключи доступа (<code>STRING_SESSION</code>, <code>API_HASH</code> и токены)!</blockquote>"
    ),
    "setup": (
        "⚙️ <b>Как подключить Golden Userbot?</b>\n\n"
        "Установка бесплатная и занимает около 10 минут. Всё делается по шагам:\n\n"
        "1️⃣ <b>Создай бота-помощника:</b>\n"
        "Зайди в @BotFather, создай нового бота, скопируй его токен и обязательно "
        "включи для него режим <b>Inline Mode</b> в настройках.\n\n"
        "2️⃣ <b>Получи ключи от своего аккаунта:</b>\n"
        "На официальном сайте <a href=\"https://my.telegram.org\">my.telegram.org</a> "
        "возьми свои <code>API_ID</code> и <code>API_HASH</code>, а затем сгенерируй "
        "ключ входа <code>STRING_SESSION</code> <i>(подробная инструкция с картинками "
        "и командами для телефона есть в нашей документации)</i>.\n\n"
        "3️⃣ <b>Запусти бота на сервере (например, Render):</b>\n"
        "Загрузи проект к себе, впиши полученные ключи в настройки (<b>Environment Variables</b>): "
        "<code>BUTTON_BOT_TOKEN</code>, <code>API_ID</code>, <code>API_HASH</code>, "
        "<code>STRING_SESSION</code>, <code>HELPER_SECRET</code> <i>(придумай любой сложный пароль)</i> "
        "и <code>WEBHOOK_URL</code> <i>(ссылка на твой сервер)</i>.\n\n"
        "4️⃣ <b>Настрой чаты в Telegram:</b>\n"
        "После запуска напиши <code>.help</code> в любом чате, чтобы увидеть все команды, "
        "и отправь <code>.work</code> в группу с MineEVO.\n\n"
        "🔐 <b>Главное правило:</b>\n"
        "<blockquote><u>Никому и никуда не скидывай</u> свои ключи и токен! "
        "По ним можно войти в твой аккаунт.</blockquote>"
    ),
    "docs": (
        "📚 <b>Подробная документация</b>\n\n"
        "Вся полная информация по проекту собрана на нашей официальной странице на <b>GitHub</b>:\n\n"
        "📖 <b>Что ты там найдёшь:</b>\n"
        "• Пошаговую инструкцию по установке с нуля <i>(включая гайд для телефона через Termux)</i>\n"
        "• Полный список всех команд с живыми примерами\n"
        "• Описание всех настроек и переменных окружения\n"
        "• Правила безопасности и историю обновлений проекта\n\n"
        "🔗 <b>Открыть репозиторий:</b>\n"
        "<a href=\"https://github.com/Daniil-Ky/Golden_Userbot\">github.com/Daniil-Ky/Golden_Userbot</a>"
    ),
    "clan": (
        "🏆 <b>Клан Golden Newbies</b>\n\n"
        "<b>Golden Newbies</b> — твой новый игровой дом!\n\n"
        "Ты уже разобрался в игре и не нуб, но ещё не в мировом топе? "
        "Прокачал персонажа, но скучно играть в одиночку? Пора это менять! "
        "Мы собираем активных и прокачанных новичков для совместной игры и развития.\n\n"
        "📋 <b>Как вступить в клан (2 простых шага):</b>\n"
        "1️⃣ Сначала запусти саму игру по кнопке ниже <i>(если ещё не запускал — без этого бот не примет заявку в клан)</i>.\n"
        "2️⃣ Нажми кнопку подтверждения <b>«Я запустил(а) MineEVO»</b>, чтобы получить кнопку вступления."
    ),
    "clan_join": (
        "⚔️ <b>Финальный шаг — отправка заявки в клан</b>\n\n"
        "Нажми на кнопку ниже, чтобы перейти в чат с ботом MineEVO.\n\n"
        "⚠️ <b>Обрати внимание:</b>\n"
        "<blockquote>Нажатие на кнопку <u>только вставит команду</u> <code>Клан вступить 2147</code> "
        "в строку ввода сообщения. Чтобы заявка сработала и ты попал в клан, "
        "<b>обязательно нажми кнопку отправки</b> в Telegram!</blockquote>"
    ),
}

INFO_KEYBOARDS = {
    "mineevo": [[InlineKeyboardButton("🏆 Клан Golden Newbies", callback_data="info:clan")]],
    "golden": [[InlineKeyboardButton("🔒 Может ли другой человек пользоваться моим ботом?", callback_data="info:privacy")]],
    "docs": [[InlineKeyboardButton("🌐 Открыть репозиторий на GitHub", url="https://github.com/Daniil-Ky/Golden_Userbot")]],
    "clan": [
        [InlineKeyboardButton("1️⃣ Запустить MineEVO", url=MINEEVO_REFERRAL_URL)],
        [InlineKeyboardButton("2️⃣ ✅ Я запустил(а) MineEVO", callback_data="info:clan_join")],
    ],
    "clan_join": [
        [InlineKeyboardButton("⚔️ Вступить в клан Golden Newbies", url="https://t.me/mine_evo_bot?text=%D0%9A%D0%BB%D0%B0%D0%BD+%D0%B2%D1%81%D1%82%D1%83%D0%BF%D0%B8%D1%82%D1%8C+2147")],
    ],
}

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_message:
        await update.effective_message.reply_text(
            "Привет! Я HelperBot проекта Golden Userbot. Выберите раздел:",
            reply_markup=HELPER_MENU,
        )

async def helper_info_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    if not message or not message.text:
        return
    mapping = {
        "🎮 Что такое MineEVO?": "mineevo",
        "🤖 Что такое Golden Userbot?": "golden",
        "⚙️ Как подключить Golden Userbot?": "setup",
        "📚 Подробная документация": "docs",
    }
    key = mapping.get(message.text.strip())
    if not key:
        return
    text = INFO_TEXTS[key]
    keyboard = INFO_KEYBOARDS.get(key)
    await message.reply_text(
        text, parse_mode=ParseMode.HTML, disable_web_page_preview=True,
        reply_markup=InlineKeyboardMarkup(keyboard) if keyboard else None,
    )

async def helper_info_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query or not query.data or not query.data.startswith("info:"):
        return
    key = query.data.split(":", 1)[1]
    await query.answer()
    if key == "privacy":
        text = (
            "🔒 <b>Почему другой человек не может пользоваться твоим ботом?</b>\n\n"
            "Юзербот — это не обычный общий бот из поиска, а программа, которая "
            "привязана <b>лично к твоему аккаунту Telegram</b> через ключ входа "
            "(<code>STRING_SESSION</code>).\n\n"
            "💡 <b>Что это значит на практике:</b>\n"
            "• Все команды работают только от твоего имени и в твоих чатах.\n"
            "• Другой человек не сможет подключиться к твоему запущенному боту со своего аккаунта.\n"
            "• Чтобы у друга работал такой же помощник, ему нужно <b>самостоятельно</b> "
            "настроить его на свои ключи по инструкции.\n\n"
            "⚠️ <b>Правило безопасности:</b>\n"
            "<blockquote><u>Никогда не давай</u> друзьям свой <code>STRING_SESSION</code>, "
            "<code>API_HASH</code> или токен бота — это равносильно передаче пароля от аккаунта.</blockquote>"
        )
    else:
        text = INFO_TEXTS.get(key)
    if not text:
        return
    keyboard = INFO_KEYBOARDS.get(key)
    await query.message.reply_text(
        text,
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
        reply_markup=InlineKeyboardMarkup(keyboard) if keyboard else HELPER_MENU,
    )

_application = None
_webhook_path = None
_cleanup_task = None


async def initialize():
    global _application
    _application = Application.builder().token(BOT_TOKEN).build()
    _application.add_handler(CommandHandler("start", start_command))
    _application.add_handler(CallbackQueryHandler(helper_info_callback, pattern=r"^info:"))
    _application.add_handler(MessageHandler(
        filters.ChatType.PRIVATE & (filters.PHOTO | filters.Document.IMAGE),
        helper_media_upload_handler,
    ))
    _application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & ~filters.PHOTO & ~filters.Document.ALL, helper_info_message))
    _application.add_handler(InlineQueryHandler(inline_handler))
    _application.add_handler(ChosenInlineResultHandler(chosen_inline_result_handler))
    _application.add_handler(CallbackQueryHandler(callback_handler))
    await _application.initialize()
    await _application.start()


async def configure_webhook(public_url):
    global _webhook_path
    webhook_secret = os.environ.get("WEBHOOK_SECRET", "").strip()
    if not webhook_secret:
        webhook_secret = secrets.token_urlsafe(24)

    _webhook_path = f"/telegram/webhook/{webhook_secret}"
    full_url = f"{public_url.rstrip('/')}{_webhook_path}"

    await _application.bot.set_webhook(
        url=full_url,
        secret_token=webhook_secret,
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=False,
    )
    return _webhook_path, full_url


async def telegram_webhook(request):
    webhook_secret = request.app["webhook_secret"]
    supplied = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if webhook_secret and supplied != webhook_secret:
        return web.json_response({"ok": False, "error": "unauthorized"}, status=401)

    try:
        data = await request.json()
        update = Update.de_json(data, request.app["bot"])
        if update is not None:
            await request.app["application"].update_queue.put(update)
        return web.Response(text="OK")
    except Exception:
        logger.exception("Telegram webhook update failed")
        return web.json_response({"ok": False, "error": "bad_update"}, status=400)


def get_webhook_secret():
    return _webhook_path.rsplit("/", 1)[-1] if _webhook_path else ""


def get_application():
    return _application


async def shutdown():
    global _cleanup_task
    if _cleanup_task:
        _cleanup_task.cancel()
        _cleanup_task = None
    if _application:
        try:
            await _application.bot.delete_webhook(drop_pending_updates=False)
        except Exception:
            logger.exception("Не удалось удалить webhook")
        await _application.stop()
        await _application.shutdown()
