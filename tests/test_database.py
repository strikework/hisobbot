import asyncio
from datetime import date

from database.db import AttendanceRecord, Database


def rec(tg=1, d=date(2026, 12, 1), worked=11.0, msg=10, name="Ali Valiyev"):
    return AttendanceRecord(d, tg, None, name, "08:00", "20:00", 1.0, worked, -100, msg)


def run(coro):
    return asyncio.run(coro)


def make(tmp_path):
    db = Database(tmp_path / "t.sqlite3")
    run(db.init())
    return db


def test_duplicate_updates_not_duplicates(tmp_path):
    db = make(tmp_path)
    run(db.upsert_user(1, None, "Ali Valiyev"))
    assert run(db.save_attendance(rec())) == "created"
    assert run(db.save_attendance(rec(worked=8.0, msg=11))) == "updated"
    rows = run(db.all_records())
    assert len(rows) == 1 and rows[0]["worked_hours"] == 8.0 and rows[0]["version"] == 2


def test_users_are_isolated(tmp_path):
    db = make(tmp_path)
    run(db.upsert_user(1, None, "Ali"))
    run(db.upsert_user(2, "vali", "Vali"))
    run(db.save_attendance(rec(tg=1, worked=11.0)))
    run(db.save_attendance(rec(tg=2, worked=4.0, name="Vali")))
    by_user = {r["telegram_id"]: r["worked_hours"] for r in run(db.all_records())}
    assert by_user == {1: 11.0, 2: 4.0}


def test_remove_stale_on_edit(tmp_path):
    db = make(tmp_path)
    run(db.upsert_user(1, None, "Ali"))
    run(db.save_attendance(rec(d=date(2026, 12, 1))))
    run(db.save_attendance(rec(d=date(2026, 12, 2))))
    stale = run(db.remove_stale(-100, 10, 1, ["2026-12-01"]))
    assert stale == ["2026-12-02"]
    assert [r["work_date"] for r in run(db.all_records())] == ["2026-12-01"]


def test_sync_queue_and_version_guard(tmp_path):
    db = make(tmp_path)
    run(db.upsert_user(1, None, "Ali"))
    run(db.save_attendance(rec()))
    pending = run(db.pending())
    assert len(pending) == 1
    run(db.save_attendance(rec(worked=5.0)))        # sinxron paytida o'zgardi
    run(db.mark_synced(pending))                      # eski versiya -> belgilanmaydi
    assert len(run(db.pending())) == 1
    run(db.mark_synced(run(db.pending())))
    assert run(db.pending()) == []


def test_summary_totals(tmp_path):
    db = make(tmp_path)
    run(db.upsert_user(1, None, "Ali"))
    run(db.save_attendance(rec(d=date(2026, 11, 30), worked=8.0)))
    run(db.save_attendance(rec(d=date(2026, 12, 1), worked=11.0)))
    row = run(db.summary_rows(2026, 12))[0]
    assert (row["total_hours"], row["total_days"], row["month_hours"]) == (19.0, 2, 11.0)
