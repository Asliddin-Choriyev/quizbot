from typing import Callable, Dict, Any, Awaitable
from urllib.parse import quote
from aiogram import BaseMiddleware
from aiogram.types import (
    TelegramObject, Update, User as TgUser,
    InlineKeyboardMarkup, InlineKeyboardButton
)
import config
from bot.database.db import Database
from bot.database import queries


class UserMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any]
    ) -> Any:
        tg_user: TgUser = data.get("event_from_user")
        if not tg_user:
            return await handler(event, data)

        db: Database = data.get("db")
        is_admin_user = config.is_admin(tg_user.id)
        is_allowed = is_admin_user or config.is_allowed_user(tg_user.id)

        if not is_allowed and db:
            async with db.get_connection() as conn:
                is_allowed = await queries.is_user_whitelisted(conn, tg_user.id)

        if not is_allowed:
            await _deny_unauthorized(event, tg_user.id)
            return None

        data["is_admin"] = is_admin_user

        if db:
            async with db.get_connection() as conn:
                user = await queries.get_user(conn, tg_user.id)
                lang = user.language_code if user else (
                    tg_user.language_code if tg_user.language_code in ("uz", "en") else config.DEFAULT_LANGUAGE
                )

                # Upsert user record
                user = await queries.upsert_user(
                    conn,
                    telegram_id=tg_user.id,
                    username=tg_user.username,
                    first_name=tg_user.first_name,
                    last_name=tg_user.last_name,
                    language_code=lang,
                    is_admin=is_admin_user
                )
                data["user"] = user
                data["lang"] = user.language_code
        else:
            data["lang"] = config.DEFAULT_LANGUAGE

        return await handler(event, data)


async def _deny_unauthorized(event: TelegramObject, user_id: int):
    """Send a clean access-denied response for unauthorized users without saving or running handlers."""
    if not isinstance(event, Update):
        return

    try:
        if event.message and event.message.chat.type == "private":
            prefill_text = (
                f"Assalomu alaykum! Menga botdan foydalanish uchun ruxsat kerak. "
                f"Mening Telegram ID: {user_id}"
            )
            contact_url = f"https://t.me/nodira_usmonovna1506?text={quote(prefill_text)}"
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="📩 Bog'lanish", url=contact_url)]
            ])
            await event.message.answer(
                "🔒 Sizda botdan foydalanish huquqi yo'q.\n"
                "Agar botdan foydalanmoqchi bo'lsangiz, quyidagi tugma orqali biz bilan bog'laning!\n\n"
                f"🆔 Sizning ID: <code>{user_id}</code>",
                reply_markup=kb,
                parse_mode="HTML"
            )
        elif event.callback_query:
            await event.callback_query.answer(
                "🔒 Sizda botdan foydalanish huquqi yo'q. Bog'lanish uchun @nodira_usmonovna1506 ga yozing.",
                show_alert=True
            )
        elif event.inline_query:
            await event.inline_query.answer(
                results=[],
                cache_time=1,
                is_personal=True
            )
    except Exception:
        pass
