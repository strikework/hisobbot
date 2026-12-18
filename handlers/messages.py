"""Guruhdagi davomad xabarlarini (yangi va tahrirlangan) qayta ishlash."""
from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.types import Message

from config import Settings
from database.db import AttendanceRecord, Database
from services.google_sheets import SheetsService
from services.parser import EXAMPLE, looks_like_attendance, parse_message
from services.report import fmt_hours

log = logging.getLogger(__name__)
router = Router(name="messages")

GROUP_TYPES = {"group", "supergroup"}


async def process(message: Message, db: Database, sheets: SheetsService, settings: Settings, edited: bool) -> None:
    if settings.group_chat_id is not None and message.chat.id != settings.group_chat_id:
        return
    user = message.from_user
    if user is None or user.is_bot:
        # Anonim administrator / kanal nomidan xabar: kim yuborganini aniqlab bo'lmaydi
        return
    text = message.text or ""

    if not looks_like_attendance(text):
        if edited:  # xabar davomad formatidan chiqib ketgan bo'lsa, undan olingan yozuvlarni olib tashlaymiz
            removed = await db.remove_stale(message.chat.id, message.message_id, user.id, [])
            if removed:
                sheets.schedule_sync(db)
                log.info("Tahrirlash: user=%s xabar=%s yozuvlar o'chirildi %s", user.id, message.message_id, removed)
                await message.reply("♻️ Xabar tahrirlandi: oldingi davomad yozuvlari o'chirildi.")
        return

    result = parse_message(text)
    await db.upsert_user(user.id, user.username, user.full_name)

    lines: list[str] = []
    for e in result.entries:
        status = await db.save_attendance(AttendanceRecord(
            work_date=e.work_date,
            telegram_id=user.id,
            username=user.username,
            full_name=user.full_name,
            start_time=e.start.strftime("%H:%M"),
            end_time=e.end.strftime("%H:%M"),
            deduction=e.deduction,
            worked_hours=e.worked_hours,
            chat_id=message.chat.id,
            message_id=message.message_id,
        ))
        mark = "🔄" if status == "updated" else "➕"
        lines.append(f"{mark} {e.work_date:%d.%m.%Y} — {e.start:%H:%M}–{e.end:%H:%M} → {fmt_hours(e.worked_hours)} soat")

    removed: list[str] = []
    if edited:
        removed = await db.remove_stale(
            message.chat.id, message.message_id, user.id, [e.work_date.isoformat() for e in result.entries]
        )

    if result.entries or removed:
        sheets.schedule_sync(db)
    log.info(
        "Davomad: user=%s (@%s) msg=%s edited=%s saved=%d off=%d errors=%d removed=%d",
        user.id, user.username, message.message_id, edited,
        len(result.entries), len(result.days_off), len(result.errors), len(removed),
    )

    out: list[str] = []
    if result.entries and settings.reply_on_success:
        total = sum(e.worked_hours for e in result.entries)
        out.append(f"✅ {user.full_name}, davomad saqlandi:\n" + "\n".join(lines) + f"\nJami: {fmt_hours(total)} soat")
    if removed:
        out.append("🗑 Tahrir tufayli olib tashlandi: " + ", ".join(d[8:10] + "." + d[5:7] + "." + d[:4] for d in removed))
    if result.days_off and settings.reply_on_success:
        out.append("🗓 Grafik/dam olish kunlari (yozilmadi): " + ", ".join(f"{d:%d.%m.%Y}" for d in result.days_off))
    if result.warnings:
        out.append("ℹ️ " + "\nℹ️ ".join(result.warnings))
    if result.errors:
        head = "⚠️ Ba'zi kunlarda xatolik bor:" if result.entries else "❌ Xabarni o'qib bo'lmadi:"
        out.append(head + "\n" + "\n".join(f"• {e}" for e in result.errors)
                   + f"\n\nTo'g'ri format:\n{EXAMPLE}\n(xabarni tahrirlasangiz, bot yangilaydi)")
    if out:
        await message.reply("\n\n".join(out))


@router.message(F.chat.type.in_(GROUP_TYPES), F.text)
async def on_new_message(message: Message, db: Database, sheets: SheetsService, settings: Settings) -> None:
    await process(message, db, sheets, settings, edited=False)


@router.edited_message(F.chat.type.in_(GROUP_TYPES), F.text)
async def on_edited_message(message: Message, db: Database, sheets: SheetsService, settings: Settings) -> None:
    await process(message, db, sheets, settings, edited=True)
