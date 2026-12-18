"""Hamma foydalanuvchilar uchun buyruqlar."""
from __future__ import annotations

import logging
import re

from aiogram import Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import Message

from config import Settings
from database.db import Database
from services import report

log = logging.getLogger(__name__)
router = Router(name="commands")

HELP_TEXT = (
    "📖 Foydalanish yo'riqnomasi\n\n"
    "Guruhga davomadni shu formatda yuboring (bir xabarda bir nechta kun bo'lishi mumkin):\n"
    "01.12.2026 08:00/20:00 02.12.2026 08:00/17:00 06.12.2026 График\n\n"
    "• Xabar sana bilan boshlanishi kerak; «График» — dam olish kuni (yozilmaydi)\n"
    "• Xabarni tahrirlasangiz yoki shu sanaga qayta yuborsangiz, eski yozuv yangilanadi\n\n"
    "Chegirma ketish vaqtiga qarab: ≤12:00 → 0 soat, 12:01–16:00 → 0.5 soat, 16:01 dan keyin → 1 soat\n\n"
    "Buyruqlar:\n"
    "/report — bugungi davomad\n"
    "/month — joriy oy hisoboti (/month 11.2026 — boshqa oy)\n"
    "/total — barcha xodimlarning umumiy soatlari\n"
    "/chatid — bu chat ID'sini ko'rsatadi\n"
    "/help — shu yo'riqnoma\n\n"
    "Administratorlar uchun: /admin, /export, /users"
)


def can_view(message: Message, settings: Settings) -> bool:
    """Hisobotlarni adminlar hamma joyda, boshqalar faqat ishchi guruhda ko'ra oladi."""
    user = message.from_user
    if user is None:
        return False
    if user.id in settings.admin_ids:
        return True
    if settings.group_chat_id is not None:
        return message.chat.id == settings.group_chat_id
    return message.chat.type in {"group", "supergroup"}


async def reply_long(message: Message, text: str) -> None:
    for part in report.chunks(text):
        await message.answer(part)


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await message.answer(
        "👋 Salom! Men davomad botiman.\n"
        "Guruhga davomad xabarini yuboring — men uni avtomatik hisoblab, Google Sheets'ga yozaman.\n\n"
        "Batafsil: /help"
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(HELP_TEXT)


@router.message(Command("chatid"))
async def cmd_chatid(message: Message) -> None:
    await message.answer(f"Chat ID: {message.chat.id}\nSizning ID: {message.from_user.id if message.from_user else '—'}")


@router.message(Command("report"))
async def cmd_report(message: Message, db: Database, settings: Settings) -> None:
    if not can_view(message, settings):
        await message.answer("Bu buyruq faqat ishchi guruhda ishlaydi.")
        return
    await reply_long(message, await report.daily_report(db, settings.now().date()))


@router.message(Command("month"))
async def cmd_month(message: Message, command: CommandObject, db: Database, settings: Settings) -> None:
    if not can_view(message, settings):
        await message.answer("Bu buyruq faqat ishchi guruhda ishlaydi.")
        return
    now = settings.now()
    year, month = now.year, now.month
    if command.args:
        m = re.fullmatch(r"(\d{1,2})[./-](\d{4})", command.args.strip())
        if not m or not 1 <= int(m.group(1)) <= 12:
            await message.answer("Format: /month 11.2026")
            return
        month, year = int(m.group(1)), int(m.group(2))
    await reply_long(message, await report.month_report(db, year, month))


@router.message(Command("total"))
async def cmd_total(message: Message, db: Database, settings: Settings) -> None:
    if not can_view(message, settings):
        await message.answer("Bu buyruq faqat ishchi guruhda ishlaydi.")
        return
    await reply_long(message, await report.total_report(db))
