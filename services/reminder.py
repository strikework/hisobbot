"""Toshkent vaqti bo'yicha kunlik eslatmalar (APScheduler).

Qayta ishga tushganda: cron joblar qaytadan ro'yxatdan o'tadi, shuningdek so'nggi 2 soat ichida
o'tkazib yuborilgan eslatma (SQLite jurnali bo'yicha hali yuborilmagan bo'lsa) darhol yuboriladi.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import timedelta

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from config import Settings
from database.db import Database
from services.google_sheets import SheetsService

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ReminderSpec:
    kind: str
    hour: int
    minute: int
    text: str


REMINDERS = (
    ReminderSpec(
        "noon", 12, 0,
        "⏰ Eslatma: davomad ma'lumotlarini yuborish vaqti!\n"
        "Namuna: 01.12.2026 08:00/20:00",
    ),
    ReminderSpec(
        "evening", 20, 30,
        "🌙 Kunlik davomadni yakunlash vaqti! Bugungi ketish vaqtingizni yuborishni unutmang.",
    ),
)
CATCH_UP_WINDOW = timedelta(hours=2)


async def send_reminder(bot: Bot, db: Database, settings: Settings, spec: ReminderSpec) -> None:
    if settings.group_chat_id is None:
        return
    today = settings.now().date()
    if await db.reminder_done(today.isoformat(), spec.kind):
        return
    text = spec.text
    if spec.kind == "evening":
        missing = await db.missing_for_date(today.isoformat())
        if missing:
            text += "\n\nBugun hali ma'lumot yubormaganlar: " + ", ".join(missing)
    try:
        await bot.send_message(settings.group_chat_id, text)
        await db.mark_reminder(today.isoformat(), spec.kind)
        log.info("Eslatma yuborildi: %s", spec.kind)
    except TelegramAPIError:
        log.exception("Eslatma yuborib bo'lmadi: %s", spec.kind)


async def catch_up_reminders(bot: Bot, db: Database, settings: Settings) -> None:
    now = settings.now()
    for spec in REMINDERS:
        scheduled = now.replace(hour=spec.hour, minute=spec.minute, second=0, microsecond=0)
        if scheduled <= now < scheduled + CATCH_UP_WINDOW:
            await send_reminder(bot, db, settings, spec)


def setup_scheduler(bot: Bot, db: Database, sheets: SheetsService, settings: Settings) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone=settings.timezone)
    for spec in REMINDERS:
        scheduler.add_job(
            send_reminder,
            CronTrigger(hour=spec.hour, minute=spec.minute, timezone=settings.timezone),
            kwargs={"bot": bot, "db": db, "settings": settings, "spec": spec},
            id=f"reminder_{spec.kind}",
            replace_existing=True,
            misfire_grace_time=1800,
            coalesce=True,
        )
    # Sheets vaqtincha ishlamagan bo'lsa, har 2 daqiqada qayta urinadi
    scheduler.add_job(
        sheets.sync_pending,
        IntervalTrigger(minutes=2),
        kwargs={"db": db},
        id="sheets_sync",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    if settings.group_chat_id is None:
        log.warning("GROUP_CHAT_ID berilmagan — eslatmalar yuborilmaydi")
    return scheduler
