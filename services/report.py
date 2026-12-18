"""Hisobotlarni matn va CSV ko'rinishida tayyorlash."""
from __future__ import annotations

import csv
import io
from datetime import date

from database.db import Database

MONTHS_UZ = [
    "", "yanvar", "fevral", "mart", "aprel", "may", "iyun",
    "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr",
]


def fmt_hours(h: float) -> str:
    return f"{h:.2f}".rstrip("0").rstrip(".")


def fmt_date(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{d}.{m}.{y}"


def chunks(text: str, limit: int = 3800) -> list[str]:
    """Telegram 4096 belgi cheklovi uchun qator chegarasida bo'ladi."""
    parts, cur = [], ""
    for line in text.split("\n"):
        if len(cur) + len(line) + 1 > limit and cur:
            parts.append(cur)
            cur = ""
        cur += line + "\n"
    if cur.strip():
        parts.append(cur)
    return parts


async def daily_report(db: Database, day: date) -> str:
    rows = await db.day_records(day.isoformat())
    title = f"📋 Davomad — {day.strftime('%d.%m.%Y')}"
    if not rows:
        return f"{title}\n\nBugun hali hech kim ma'lumot yubormagan."
    lines = [title, ""]
    for i, r in enumerate(rows, 1):
        lines.append(f"{i}. {r['name']} — {r['start_time']}–{r['end_time']} — {fmt_hours(r['worked_hours'])} soat")
    total = sum(r["worked_hours"] for r in rows)
    lines += ["", f"Jami: {len(rows)} xodim, {fmt_hours(total)} soat"]
    return "\n".join(lines)


async def month_report(db: Database, year: int, month: int) -> str:
    rows = await db.month_summary(year, month)
    title = f"📅 {year}-yil {MONTHS_UZ[month]} oyi hisoboti"
    if not rows:
        return f"{title}\n\nMa'lumot topilmadi."
    lines = [title, ""]
    for i, r in enumerate(rows, 1):
        lines.append(f"{i}. {r['full_name']} — {fmt_hours(r['hours'])} soat ({r['days']} kun)")
    lines += ["", f"Jami: {fmt_hours(sum(r['hours'] for r in rows))} soat"]
    return "\n".join(lines)


async def total_report(db: Database) -> str:
    rows = await db.total_summary()
    if not rows:
        return "📊 Umumiy hisobot\n\nMa'lumot topilmadi."
    lines = ["📊 Barcha xodimlarning umumiy ishlagan soatlari", ""]
    for i, r in enumerate(rows, 1):
        lines.append(f"{i}. {r['full_name']} — {fmt_hours(r['hours'])} soat ({r['days']} kun)")
    lines += ["", f"Jami: {fmt_hours(sum(r['hours'] for r in rows))} soat"]
    return "\n".join(lines)


async def users_report(db: Database) -> str:
    rows = await db.users_overview()
    if not rows:
        return "👥 Foydalanuvchilar yo'q."
    lines = ["👥 Foydalanuvchilar", ""]
    for i, r in enumerate(rows, 1):
        uname = f"@{r['username']}" if r["username"] else "username yo'q"
        lines.append(f"{i}. {r['full_name']} | {uname} | ID {r['telegram_id']} | {r['days']} kun | {fmt_hours(r['hours'])} soat")
    return "\n".join(lines)


async def export_csv(db: Database) -> bytes:
    rows = await db.all_records()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Date", "Telegram_ID", "Username", "Full_Name", "Start_Time", "End_Time",
                "Deduction", "Worked_Hours", "Message_ID", "Created_At"])
    for r in rows:
        w.writerow([fmt_date(r["work_date"]), r["telegram_id"], r["username"] or "", r["full_name"],
                    r["start_time"], r["end_time"], r["deduction"], r["worked_hours"],
                    r["message_id"] or "", r["created_at"]])
    return buf.getvalue().encode("utf-8-sig")  # Excel uchun BOM
