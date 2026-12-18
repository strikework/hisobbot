"""Handler oqimi: haqiqiy SQLite + soxta Telegram xabari."""
import asyncio
from types import SimpleNamespace

from config import Settings
from database.db import Database
from handlers.messages import process
from pathlib import Path


class FakeMsg:
    def __init__(self, text, uid=1, name="Ali Valiyev", username=None, mid=1, is_bot=False):
        self.text = text
        self.message_id = mid
        self.chat = SimpleNamespace(id=-100, type="supergroup")
        self.from_user = SimpleNamespace(id=uid, full_name=name, username=username, is_bot=is_bot)
        self.replies = []

    async def reply(self, t):
        self.replies.append(t)


class FakeSheets:
    def __init__(self):
        self.calls = 0

    def schedule_sync(self, db):
        self.calls += 1


def settings():
    return Settings("t", frozenset({1}), -100, "sid", Path("x.json"), "Asia/Tashkent", Path("d"), Path("l"), True)


def run_flow(tmp_path, steps):
    async def go():
        db = Database(tmp_path / "f.sqlite3")
        await db.init()
        sh = FakeSheets()
        for msg, edited in steps:
            await process(msg, db, sh, settings(), edited)
        return db, sh

    return asyncio.run(go())


def test_save_without_username_and_error_reply(tmp_path):
    ok = FakeMsg("01.12.2026 08:00/20:00 02.12.2026 График")
    bad = FakeMsg("05.12.2026 25:00/20:00", uid=2, name="Vali", mid=2)
    chat = FakeMsg("salom hammaga", mid=3)
    db, sh = run_flow(tmp_path, [(ok, False), (bad, False), (chat, False)])
    rows = asyncio.run(db.all_records())
    assert len(rows) == 1 and rows[0]["telegram_id"] == 1 and rows[0]["username"] is None
    assert "11 soat" in ok.replies[0]
    assert "❌" in bad.replies[0] and chat.replies == []
    assert sh.calls == 1


def test_edit_replaces_and_removes(tmp_path):
    first = FakeMsg("01.12.2026 08:00/20:00 02.12.2026 08:00/17:00", mid=7)
    edited = FakeMsg("01.12.2026 08:00/12:00", mid=7)
    db, _ = run_flow(tmp_path, [(first, False), (edited, True)])
    rows = asyncio.run(db.all_records())
    assert [(r["work_date"], r["worked_hours"]) for r in rows] == [("2026-12-01", 4.0)]


def test_bot_sender_ignored(tmp_path):
    m = FakeMsg("01.12.2026 08:00/20:00", is_bot=True)
    db, _ = run_flow(tmp_path, [(m, False)])
    assert asyncio.run(db.all_records()) == []
