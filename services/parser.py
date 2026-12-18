"""Davomad xabarini tahlil qilish.

Namuna:
    01.12.2026 08:00/20:00 02.12.2026 08:00/20:00 06.12.2026 График

Har bir sanadan keyingi matn (keyingi sanagacha) shu kunning ma'lumoti hisoblanadi:
    * "HH:MM/HH:MM"  -> ish kuni
    * "График"       -> dam olish / grafik kuni (yozilmaydi)
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, time

from services.calculator import InvalidTimeRange, calculate

# Sana: DD.MM.YYYY (ajratuvchi . / - ; ikkala ajratuvchi bir xil bo'lishi shart)
DATE_RE = re.compile(r"(?<![\d:])(\d{1,2})([./-])(\d{1,2})\2(\d{2,4})(?!\d)")
TIME_RANGE_RE = re.compile(r"(\d{1,2}):(\d{2})\s*[/\-–—]\s*(\d{1,2}):(\d{2})")
DAY_OFF_RE = re.compile(r"(график|grafik|выходной(?:\s+день)?)[.!]*", re.IGNORECASE)

EXAMPLE = "01.12.2026 08:00/20:00 02.12.2026 08:00/17:00 06.12.2026 График"


@dataclass(frozen=True)
class DayEntry:
    work_date: date
    start: time
    end: time
    deduction: float
    worked_hours: float


@dataclass
class ParseResult:
    entries: list[DayEntry] = field(default_factory=list)
    days_off: list[date] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def looks_like_attendance(text: str | None) -> bool:
    """Xabar davomad xabari deb hisoblanadimi: matn sana bilan boshlanishi kerak."""
    return bool(text) and DATE_RE.match(text.lstrip()) is not None


def _fmt(d: date) -> str:
    return d.strftime("%d.%m.%Y")


def _make_time(hh: str, mm: str) -> time | None:
    h, m = int(hh), int(mm)
    if 0 <= h <= 23 and 0 <= m <= 59:
        return time(h, m)
    return None


def parse_message(text: str) -> ParseResult:
    result = ParseResult()
    matches = list(DATE_RE.finditer(text))
    seen: dict[date, str] = {}  # sana -> "work" | "off"
    work: dict[date, DayEntry] = {}
    off: dict[date, None] = {}

    for i, m in enumerate(matches):
        label = m.group(0)
        end_pos = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        segment = text[m.end():end_pos].strip(" \t\r\n,;")

        day, month, year_s = int(m.group(1)), int(m.group(3)), m.group(4)
        if len(year_s) != 4:
            result.errors.append(f"{label}: yil 4 xonali bo'lishi kerak (masalan 2026)")
            continue
        try:
            d = date(int(year_s), month, day)
            if not 2000 <= d.year <= 2100:
                raise ValueError
        except ValueError:
            result.errors.append(f"{label}: sana noto'g'ri (bunday sana mavjud emas)")
            continue

        if not segment:
            result.errors.append(f"{label}: vaqt ko'rsatilmagan (kutilgan: 08:00/20:00 yoki График)")
            continue

        if DAY_OFF_RE.fullmatch(segment):
            kind, entry = "off", None
        else:
            tm = TIME_RANGE_RE.fullmatch(segment)
            if not tm:
                result.errors.append(f"{label}: vaqt formati noto'g'ri «{segment}» (kutilgan: 08:00/20:00)")
                continue
            start = _make_time(tm.group(1), tm.group(2))
            end = _make_time(tm.group(3), tm.group(4))
            if start is None or end is None:
                result.errors.append(f"{label}: vaqt noto'g'ri «{segment}» (soat 00–23, daqiqa 00–59)")
                continue
            try:
                calc = calculate(start, end)
            except InvalidTimeRange as exc:
                result.errors.append(f"{label}: {exc}")
                continue
            kind = "work"
            entry = DayEntry(d, start, end, calc.deduction, calc.worked_hours)

        if d in seen:
            result.warnings.append(f"{_fmt(d)} xabarda bir necha marta uchradi — oxirgisi hisobga olindi")
            work.pop(d, None)
            off.pop(d, None)
        seen[d] = kind
        if kind == "work":
            work[d] = entry  # type: ignore[assignment]
        else:
            off[d] = None

    result.entries = [work[d] for d in sorted(work)]
    result.days_off = sorted(off)
    return result
