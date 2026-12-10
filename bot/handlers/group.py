import logging
from aiogram import Router, F
from aiogram.filters import Command, CommandStart
from aiogram.types import Message, CallbackQuery
from aiogram.enums import ChatType

logger = logging.getLogger(__name__)
router = Router(name="group")

# Filter for groups and supergroups
router.message.filter(F.chat.type.in_([ChatType.GROUP, ChatType.SUPERGROUP]))

DISABLED_MSG_UZ = (
    "⛔️ Guruhda test o'tkazish funksiyasi xavfsizlik sababli o'chirilgan.\n"
    "Testlarni faqat botning shaxsiy chatida ishlash mumkin."
)
DISABLED_MSG_EN = (
    "⛔️ Group quizzes are disabled for security reasons.\n"
    "Quizzes can only be taken in private chat with the bot."
)


@router.message(Command("quiz"))
@router.message(CommandStart())
@router.message(Command("stop", "cancel", "top", ignore_mention=True))
async def handle_group_disabled(message: Message, lang: str = "uz"):
    await message.reply(DISABLED_MSG_UZ if lang == "uz" else DISABLED_MSG_EN)


@router.callback_query(F.data.startswith(("gjoin:", "gstart:", "gans:")))
async def handle_group_callbacks_disabled(callback: CallbackQuery, lang: str = "uz"):
    await callback.answer(DISABLED_MSG_UZ if lang == "uz" else DISABLED_MSG_EN, show_alert=True)
