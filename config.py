
"""Dastur sozlamalari (Environment Variables dan o'qiladi)."""
from __future__ import annotations

import os
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _path(value: str | None, default: str) -> Path:
    p = Path((value or "").strip() or default)
    return p if p.is_absolute() else BASE_DIR / p


def _bool(value: str | None, default: bool = True) -> bool:
    if value is None or not value.strip():
        return default
    return value.strip().lower() in {"1", "true", "yes", "on", "ha"}


def _ids(value: str | None) -> frozenset[int]:
    result: set[int] = set()
    for part in (value or "").replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            result.add(int(part))
        except ValueError as exc:
            raise RuntimeError(
                f"ADMIN_IDS ichida noto'g'ri ID: {part!r}"
            ) from exc
    return frozenset(result)


@dataclass(frozen=True)
class Settings:
    bot_token: str
    admin_ids: frozenset[int]
    group_chat_id: int | None
    google_sheet_id: str
    google_credentials: dict
    timezone: str
    db_path: Path
    log_file: Path
    reply_on_success: bool

    def now(self) -> datetime:
        return datetime.now(ZoneInfo(self.timezone))

    @property
    def sheet_url(self) -> str:
        return (
            f"https://docs.google.com/spreadsheets/d/"
            f"{self.google_sheet_id}"
        )


def load_settings() -> Settings:
    token = os.getenv("BOT_TOKEN", "").strip()
    sheet_id = os.getenv("GOOGLE_SHEET_ID", "").strip()

    if not token:
        raise RuntimeError("BOT_TOKEN ko'rsatilmagan")

    if not sheet_id:
        raise RuntimeError("GOOGLE_SHEET_ID ko'rsatilmagan")

    # Google credentials JSON ma'lumotini Render'dan olish
    creds_raw = os.getenv("GOOGLE_CREDS", "").strip()

    if not creds_raw:
        raise RuntimeError("GOOGLE_CREDS Render Environment'da ko'rsatilmagan")

    try:
        credentials = json.loads(creds_raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            "GOOGLE_CREDS noto'g'ri JSON formatida"
        ) from exc

    if not isinstance(credentials, dict):
        raise RuntimeError("GOOGLE_CREDS JSON object bo'lishi kerak")

    group_raw = os.getenv("GROUP_CHAT_ID", "").strip()

    try:
        group_id = int(group_raw) if group_raw else None
    except ValueError as exc:
        raise RuntimeError(
            "GROUP_CHAT_ID butun son bo'lishi kerak"
        ) from exc

    tz = os.getenv("TIMEZONE", "").strip() or "Asia/Tashkent"
    ZoneInfo(tz)

    return Settings(
        bot_token=token,
        admin_ids=_ids(os.getenv("ADMIN_IDS")),
        group_chat_id=group_id,
        google_sheet_id=sheet_id,
        google_credentials=credentials,
        timezone=tz,
        db_path=_path(
            os.getenv("DB_PATH"),
            "data/attendance.sqlite3"
        ),
        log_file=_path(
            os.getenv("LOG_FILE"),
            "logs/bot.log"
        ),
        reply_on_success=_bool(
            os.getenv("REPLY_ON_SUCCESS"), True
        ),
    )
