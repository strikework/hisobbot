
"""Google Sheets bilan ishlash (gspread)."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime

import gspread
from gspread.exceptions import WorksheetNotFound
from google.oauth2.service_account import Credentials

from config import Settings

log = logging.getLogger(__name__)

ATTENDANCE_HEADERS = [
    "Date", "Telegram_ID", "Username", "Full_Name", "Start_Time",
    "End_Time", "Deduction", "Worked_Hours", "Message_ID", "Created_At",
]

SUMMARY_HEADERS = [
    "Telegram_ID", "Full_Name", "Total_Worked_Hours",
    "Total_Working_Days", "Monthly_Worked_Hours",
]

DEFAULT_SHEET_NAMES = {"Sheet1", "Лист1", "Sayfa1", "Hoja 1", "Feuille 1"}


def _display_date(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{d}.{m}.{y}"


def record_to_row(r: dict) -> list:
    return [
        _display_date(r["work_date"]),
        r["telegram_id"],
        r["username"] or "",
        r["full_name"],
        r["start_time"],
        r["end_time"],
        r["deduction"],
        r["worked_hours"],
        r["message_id"] if r["message_id"] is not None else "",
        r["created_at"],
    ]


def push_rows(ws, rows: list[dict]) -> None:
    """Attendance varag'iga yozuvlarni sinxronlaydi."""
    values = ws.get_all_values()
    index: dict[tuple[str, str], int] = {}

    for n, row in enumerate(values[1:], start=2):
        if len(row) >= 2:
            index.setdefault((row[0].strip(), row[1].strip()), n)

    updates, appends, deletes = [], [], []

    for r in rows:
        key = (_display_date(r["work_date"]), str(r["telegram_id"]))
        n = index.get(key)

        if r["deleted"]:
            if n:
                deletes.append(n)
        elif n:
            updates.append({
                "range": f"A{n}:J{n}",
                "values": [record_to_row(r)]
            })
        else:
            appends.append(record_to_row(r))

    if updates:
        ws.batch_update(updates, value_input_option="RAW")

    for n in sorted(set(deletes), reverse=True):
        ws.delete_rows(n)

    if appends:
        ws.append_rows(appends, value_input_option="RAW")


class SheetsService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._att = None
        self._sum = None
        self._lock = asyncio.Lock()
        self._summary_dirty = True
        self._summary_ym: tuple[int, int] | None = None
        self._tasks: set[asyncio.Task] = set()

    # ---------- Google Sheets ulanishi ----------

    @staticmethod
    def _ensure_ws(ss, title: str, headers: list[str], first: bool):
        try:
            ws = ss.worksheet(title)
        except WorksheetNotFound:
            sheets = ss.worksheets()

            if (
                first
                and len(sheets) == 1
                and sheets[0].title in DEFAULT_SHEET_NAMES
            ):
                ws = sheets[0]
                ws.update_title(title)
            else:
                ws = ss.add_worksheet(
                    title=title,
                    rows=1000,
                    cols=len(headers)
                )

        current = ws.row_values(1)

        if not current:
            ws.update(
                range_name="A1",
                values=[headers],
                value_input_option="RAW"
            )
        elif current[:len(headers)] != headers:
            log.warning(
                "%s varag'ining sarlavhalari kutilganidan farq qiladi: %s",
                title,
                current
            )

        return ws

    def _connect(self) -> None:
        if self._att is not None and self._sum is not None:
            return

        # Render Environment'dagi GOOGLE_CREDS JSON ma'lumotlari
        credentials = Credentials.from_service_account_info(
            self._settings.google_credentials,
            scopes=[
                "https://www.googleapis.com/auth/spreadsheets",
                "https://www.googleapis.com/auth/drive",
            ]
        )

        gc = gspread.authorize(credentials)

        ss = gc.open_by_key(self._settings.google_sheet_id)

        self._att = self._ensure_ws(
            ss, "Attendance", ATTENDANCE_HEADERS, first=True
        )

        self._sum = self._ensure_ws(
            ss, "Summary", SUMMARY_HEADERS, first=False
        )

        log.info("Google Sheets'ga ulandi: %s", ss.title)

    def _push_blocking(self, rows: list[dict]) -> None:
        self._connect()
        push_rows(self._att, rows)

    def _summary_blocking(self, data: list[dict]) -> None:
        self._connect()

        values = [SUMMARY_HEADERS] + [
            [
                d["telegram_id"],
                d["full_name"],
                d["total_hours"],
                d["total_days"],
                d["month_hours"],
            ]
            for d in data
        ]

        self._sum.clear()
        self._sum.update(
            range_name="A1",
            values=values,
            value_input_option="RAW"
        )

    # ---------- Umumiy API ----------

    async def sync_pending(self, db, force: bool = False) -> bool:
        """Navbatdagi o'zgarishlarni Sheets'ga yozadi."""
        async with self._lock:
            try:
                now = self._settings.now()
                ym = (now.year, now.month)

                if ym != self._summary_ym:
                    self._summary_dirty = True

                rows = await db.pending()

                if rows:
                    await asyncio.to_thread(
                        self._push_blocking, rows
                    )

                    await db.mark_synced(rows)

                    self._summary_dirty = True

                    log.info(
                        "Sheets'ga %d ta yozuv sinxronlandi",
                        len(rows)
                    )

                if self._summary_dirty or force:
                    data = await db.summary_rows(*ym)

                    await asyncio.to_thread(
                        self._summary_blocking, data
                    )

                    self._summary_dirty = False
                    self._summary_ym = ym

                return True

            except Exception:
                log.exception(
                    "Google Sheets sinxronlash muvaffaqiyatsiz; "
                    "keyinroq qayta uriniladi"
                )

                self._att = None
                self._sum = None
                self._summary_dirty = True

                return False

    def schedule_sync(self, db) -> None:
        task = asyncio.create_task(self.sync_pending(db))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
