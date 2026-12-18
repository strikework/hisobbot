"""Faqat administratorlar uchun buyruqlar: /admin, /export, /users."""
from __future__ import annotations

import logging

from aiogram import Router
from aiogram.filters import BaseFilter, Command, CommandObject
from aiogram.types import BufferedInputFile, Message

from config import Settings
from database.db import Database
from handlers.commands import reply_long
from services import report
from services.google_sheets import SheetsService

log = logging.getLogger(__name__)
router = Router(name="admin")


class IsAdmin(BaseFilter):
    async def __call__(self, message: Message, settings: Settings) -> bool:
        return bool(message.from_user and message.from_user.id in settings.admin_ids)


async def _private_only(message: Message) -> bool:
    if message.chat.type != "private":
        await message.answer("🔒 Maxfiylik uchun bu buyruqni botga shaxsiy chatda yuboring.")
        return False
    return True


@router.message(Command("admin"), IsAdmin())
async def cmd_admin(message: Message, command: CommandObject, db: Database, sheets: SheetsService, settings: Settings) -> None:
    if command.args and command.args.strip().lower() == "sync":
        ok = await sheets.sync_pending(db, force=True)
        log.info("Admin %s qo'lda sinxronlash: %s", message.from_user.id, "OK" if ok else "XATO")
        await message.answer("✅ Google Sheets sinxronlandi." if ok else "❌ Sinxronlash xatosi. Loglarni tekshiring.")
        return
    st = await db.stats()
    await message.answer(
        "🛠 Administrator paneli\n\n"
        f"Xodimlar: {st['users']}\n"
        f"Yozuvlar: {st['records']}\n"
        f"Sheets'ga yuborilmagan: {st['pending']}\n"
        f"Ishchi guruh ID: {settings.group_chat_id}\n"
        f"Vaqt zonasi: {settings.timezone}\n"
        f"Jadval: {settings.sheet_url}\n\n"
        "/users — xodimlar ro'yxati\n"
        "/export — barcha yozuvlar (CSV)\n"
        "/admin sync — Google Sheets bilan majburiy sinxronlash"
    )


@router.message(Command("users"), IsAdmin())
async def cmd_users(message: Message, db: Database) -> None:
    if not await _private_only(message):
        return
    log.info("Admin %s /users", message.from_user.id)
    await reply_long(message, await report.users_report(db))


@router.message(Command("export"), IsAdmin())
async def cmd_export(message: Message, db: Database, settings: Settings) -> None:
    if not await _private_only(message):
        return
    data = await report.export_csv(db)
    name = f"attendance_{settings.now():%Y%m%d_%H%M}.csv"
    log.info("Admin %s /export (%d bayt)", message.from_user.id, len(data))
    await message.answer_document(BufferedInputFile(data, filename=name), caption="📤 Davomad eksporti")


@router.message(Command("admin", "export", "users"))
async def not_admin(message: Message) -> None:
    log.warning("Ruxsatsiz urinish: user=%s", message.from_user.id if message.from_user else None)
    await message.answer("⛔ Bu buyruq faqat administratorlar uchun.")
