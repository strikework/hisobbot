"""SQLite: takroriy yozuvlarni nazorat qilish, Google Sheets bilan sinxronlash navbati va hisobotlar uchun mahalliy nusxa.

Kalit: (work_date, telegram_id) — har bir xodim har bir sana uchun faqat bitta yozuvga ega.
`version` har o'zgarishda oshadi; `synced_version` Sheets'ga yozilgan oxirgi versiya.
"""
from __future__ import annotations

import asyncio
import functools
import sqlite3
import threading
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    telegram_id INTEGER PRIMARY KEY,
    username    TEXT,
    full_name   TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS attendance (
    work_date      TEXT    NOT NULL,           -- ISO: YYYY-MM-DD
    telegram_id    INTEGER NOT NULL,
    username       TEXT,
    full_name      TEXT    NOT NULL,
    start_time     TEXT    NOT NULL,
    end_time       TEXT    NOT NULL,
    deduction      REAL    NOT NULL,
    worked_hours   REAL    NOT NULL,
    chat_id        INTEGER,
    message_id     INTEGER,
    created_at     TEXT    NOT NULL,
    updated_at     TEXT    NOT NULL,
    version        INTEGER NOT NULL DEFAULT 1,
    synced_version INTEGER NOT NULL DEFAULT 0,
    deleted        INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (work_date, telegram_id)
);
CREATE INDEX IF NOT EXISTS idx_att_msg ON attendance(chat_id, message_id, telegram_id);
CREATE TABLE IF NOT EXISTS reminder_log (
    day  TEXT NOT NULL,
    kind TEXT NOT NULL,
    PRIMARY KEY (day, kind)
);
"""

UPSERT = """
INSERT INTO attendance
    (work_date, telegram_id, username, full_name, start_time, end_time, deduction,
     worked_hours, chat_id, message_id, created_at, updated_at)
VALUES (:work_date, :telegram_id, :username, :full_name, :start_time, :end_time, :deduction,
        :worked_hours, :chat_id, :message_id, :now, :now)
ON CONFLICT(work_date, telegram_id) DO UPDATE SET
    username     = excluded.username,
    full_name    = excluded.full_name,
    start_time   = excluded.start_time,
    end_time     = excluded.end_time,
    deduction    = excluded.deduction,
    worked_hours = excluded.worked_hours,
    chat_id      = excluded.chat_id,
    message_id   = excluded.message_id,
    updated_at   = excluded.updated_at,
    version      = attendance.version + 1,
    deleted      = 0
"""


@dataclass(frozen=True)
class AttendanceRecord:
    work_date: date
    telegram_id: int
    username: str | None
    full_name: str
    start_time: str
    end_time: str
    deduction: float
    worked_hours: float
    chat_id: int | None
    message_id: int | None


def _threaded(fn):
    """Sinxron metodni lock ostida alohida oqimda bajaradigan async metodga aylantiradi."""

    @functools.wraps(fn)
    async def wrapper(self, *args, **kwargs):
        def call():
            with self._lock:
                return fn(self, *args, **kwargs)

        return await asyncio.to_thread(call)

    return wrapper


class Database:
    def __init__(self, path: Path, timezone: str = "Asia/Tashkent") -> None:
        path = Path(path)
        if str(path) != ":memory:":
            path.parent.mkdir(parents=True, exist_ok=True)
        self._tz = ZoneInfo(timezone)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA busy_timeout=5000")

    def _now(self) -> str:
        return datetime.now(self._tz).strftime("%Y-%m-%d %H:%M:%S")

    # ---------- yozish ----------
    @_threaded
    def init(self) -> None:
        with self._conn:
            self._conn.executescript(SCHEMA)

    @_threaded
    def upsert_user(self, telegram_id: int, username: str | None, full_name: str) -> None:
        with self._conn:
            self._conn.execute(
                """INSERT INTO users(telegram_id, username, full_name, updated_at) VALUES(?,?,?,?)
                   ON CONFLICT(telegram_id) DO UPDATE SET username=excluded.username,
                   full_name=excluded.full_name, updated_at=excluded.updated_at""",
                (telegram_id, username, full_name, self._now()),
            )

    @_threaded
    def save_attendance(self, rec: AttendanceRecord) -> str:
        """Yozuvni saqlaydi. 'created' yoki 'updated' qaytaradi. Boshqa foydalanuvchi yozuviga tegmaydi."""
        params = {
            "work_date": rec.work_date.isoformat(),
            "telegram_id": rec.telegram_id,
            "username": rec.username,
            "full_name": rec.full_name,
            "start_time": rec.start_time,
            "end_time": rec.end_time,
            "deduction": rec.deduction,
            "worked_hours": rec.worked_hours,
            "chat_id": rec.chat_id,
            "message_id": rec.message_id,
            "now": self._now(),
        }
        with self._conn:
            row = self._conn.execute(
                "SELECT deleted FROM attendance WHERE work_date=? AND telegram_id=?",
                (params["work_date"], rec.telegram_id),
            ).fetchone()
            self._conn.execute(UPSERT, params)
        return "created" if row is None or row["deleted"] else "updated"

    @_threaded
    def remove_stale(self, chat_id: int, message_id: int, telegram_id: int, keep_dates: list[str]) -> list[str]:
        """Tahrirlangan xabarda endi yo'q sanalarni (shu foydalanuvchining shu xabaridan) o'chiradi."""
        with self._conn:
            rows = self._conn.execute(
                "SELECT work_date FROM attendance WHERE chat_id=? AND message_id=? AND telegram_id=? AND deleted=0",
                (chat_id, message_id, telegram_id),
            ).fetchall()
            stale = [r["work_date"] for r in rows if r["work_date"] not in keep_dates]
            for d in stale:
                self._conn.execute(
                    "UPDATE attendance SET deleted=1, version=version+1, updated_at=? WHERE work_date=? AND telegram_id=?",
                    (self._now(), d, telegram_id),
                )
        return stale

    # ---------- Sheets sinxronlash navbati ----------
    @_threaded
    def pending(self) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM attendance WHERE version != synced_version ORDER BY work_date, telegram_id"
        ).fetchall()
        return [dict(r) for r in rows]

    @_threaded
    def mark_synced(self, rows: list[dict]) -> None:
        """Faqat yuborilgan versiya hali o'zgarmagan bo'lsa belgilaydi (poyga holatidan himoya)."""
        with self._conn:
            for r in rows:
                self._conn.execute(
                    "UPDATE attendance SET synced_version=version WHERE work_date=? AND telegram_id=? AND version=?",
                    (r["work_date"], r["telegram_id"], r["version"]),
                )
            self._conn.execute("DELETE FROM attendance WHERE deleted=1 AND synced_version=version")

    # ---------- hisobotlar ----------
    @_threaded
    def day_records(self, day_iso: str) -> list[dict]:
        rows = self._conn.execute(
            """SELECT a.*, u.full_name AS name FROM attendance a JOIN users u ON u.telegram_id=a.telegram_id
               WHERE a.work_date=? AND a.deleted=0 ORDER BY u.full_name COLLATE NOCASE""",
            (day_iso,),
        ).fetchall()
        return [dict(r) for r in rows]

    @_threaded
    def month_summary(self, year: int, month: int) -> list[dict]:
        rows = self._conn.execute(
            """SELECT a.telegram_id, u.full_name, ROUND(SUM(a.worked_hours),2) AS hours, COUNT(*) AS days
               FROM attendance a JOIN users u ON u.telegram_id=a.telegram_id
               WHERE a.deleted=0 AND a.work_date LIKE ?
               GROUP BY a.telegram_id ORDER BY u.full_name COLLATE NOCASE""",
            (f"{year:04d}-{month:02d}-%",),
        ).fetchall()
        return [dict(r) for r in rows]

    @_threaded
    def total_summary(self) -> list[dict]:
        rows = self._conn.execute(
            """SELECT a.telegram_id, u.full_name, ROUND(SUM(a.worked_hours),2) AS hours, COUNT(*) AS days
               FROM attendance a JOIN users u ON u.telegram_id=a.telegram_id
               WHERE a.deleted=0 GROUP BY a.telegram_id ORDER BY u.full_name COLLATE NOCASE"""
        ).fetchall()
        return [dict(r) for r in rows]

    @_threaded
    def summary_rows(self, year: int, month: int) -> list[dict]:
        """Google Sheets 'Summary' varag'i uchun."""
        rows = self._conn.execute(
            """SELECT u.telegram_id, u.full_name,
                      ROUND(COALESCE(SUM(a.worked_hours),0),2) AS total_hours,
                      COUNT(a.work_date) AS total_days,
                      ROUND(COALESCE(SUM(CASE WHEN a.work_date LIKE :ym THEN a.worked_hours END),0),2) AS month_hours
               FROM users u JOIN attendance a ON a.telegram_id=u.telegram_id AND a.deleted=0
               GROUP BY u.telegram_id ORDER BY u.full_name COLLATE NOCASE""",
            {"ym": f"{year:04d}-{month:02d}-%"},
        ).fetchall()
        return [dict(r) for r in rows]

    @_threaded
    def users_overview(self) -> list[dict]:
        rows = self._conn.execute(
            """SELECT u.telegram_id, u.username, u.full_name,
                      COUNT(a.work_date) AS days, ROUND(COALESCE(SUM(a.worked_hours),0),2) AS hours
               FROM users u LEFT JOIN attendance a ON a.telegram_id=u.telegram_id AND a.deleted=0
               GROUP BY u.telegram_id ORDER BY u.full_name COLLATE NOCASE"""
        ).fetchall()
        return [dict(r) for r in rows]

    @_threaded
    def all_records(self) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM attendance WHERE deleted=0 ORDER BY work_date, full_name COLLATE NOCASE"
        ).fetchall()
        return [dict(r) for r in rows]

    @_threaded
    def missing_for_date(self, day_iso: str) -> list[str]:
        rows = self._conn.execute(
            """SELECT full_name FROM users WHERE telegram_id NOT IN
               (SELECT telegram_id FROM attendance WHERE work_date=? AND deleted=0)
               ORDER BY full_name COLLATE NOCASE""",
            (day_iso,),
        ).fetchall()
        return [r["full_name"] for r in rows]

    @_threaded
    def stats(self) -> dict:
        c = self._conn
        return {
            "users": c.execute("SELECT COUNT(*) FROM users").fetchone()[0],
            "records": c.execute("SELECT COUNT(*) FROM attendance WHERE deleted=0").fetchone()[0],
            "pending": c.execute("SELECT COUNT(*) FROM attendance WHERE version != synced_version").fetchone()[0],
        }

    # ---------- eslatmalar jurnali ----------
    @_threaded
    def reminder_done(self, day: str, kind: str) -> bool:
        return self._conn.execute(
            "SELECT 1 FROM reminder_log WHERE day=? AND kind=?", (day, kind)
        ).fetchone() is not None

    @_threaded
    def mark_reminder(self, day: str, kind: str) -> None:
        with self._conn:
            self._conn.execute("INSERT OR IGNORE INTO reminder_log(day, kind) VALUES(?,?)", (day, kind))

    @_threaded
    def close(self) -> None:
        self._conn.close()
