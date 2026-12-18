from datetime import date

import pytest

from services.parser import looks_like_attendance, parse_message

SAMPLE = (
    "01.12.2026 08:00/20:00 02.12.2026 08:00/20:00 03.12.2026 08:00/20:00 "
    "04.12.2026 08:00/20:00 05.12.2026 08:00/20:00 06.12.2026 График"
)


def test_sample_message():
    r = parse_message(SAMPLE)
    assert not r.errors
    assert [e.work_date for e in r.entries] == [date(2026, 12, d) for d in range(1, 6)]
    assert all(e.worked_hours == 11.0 and e.deduction == 1.0 for e in r.entries)
    assert r.days_off == [date(2026, 12, 6)]


def test_multiline_and_mixed_separators():
    r = parse_message("01.12.2026 08:00-12:00\n02/12/2026 8:00 – 14:00\n03-12-2026 08:00/17:00")
    assert not r.errors
    assert [e.worked_hours for e in r.entries] == [4.0, 5.5, 8.0]


def test_day_off_variants():
    r = parse_message("01.12.2026 график 02.12.2026 ГРАФИК. 03.12.2026 Grafik")
    assert not r.errors and not r.entries
    assert len(r.days_off) == 3


def test_looks_like_attendance():
    assert looks_like_attendance("  01.12.2026 08:00/20:00")
    assert not looks_like_attendance("Salom, ertaga 12.12.2026 uchrashuv bor")
    assert not looks_like_attendance("hello")
    assert not looks_like_attendance("")
    assert not looks_like_attendance(None)


# ---------- noto'g'ri xabarlar ----------
@pytest.mark.parametrize(
    "text,fragment",
    [
        ("31.02.2026 08:00/20:00", "sana noto'g'ri"),
        ("32.12.2026 08:00/20:00", "sana noto'g'ri"),
        ("01.13.2026 08:00/20:00", "sana noto'g'ri"),
        ("01.12.26 08:00/20:00", "4 xonali"),
        ("01.12.2026 25:00/26:00", "vaqt noto'g'ri"),
        ("01.12.2026 08:60/20:00", "vaqt noto'g'ri"),
        ("01.12.2026 08:00/20", "vaqt formati noto'g'ri"),
        ("01.12.2026 8-20", "vaqt formati noto'g'ri"),
        ("01.12.2026 08:00/20:00 xato", "vaqt formati noto'g'ri"),
        ("01.12.2026", "vaqt ko'rsatilmagan"),
        ("01.12.2026 20:00/08:00", "kelish vaqtidan keyin"),
        ("01.12.2026 08:00/08:00", "kelish vaqtidan keyin"),
    ],
)
def test_invalid_messages(text, fragment):
    r = parse_message(text)
    assert not r.entries
    assert len(r.errors) == 1
    assert fragment in r.errors[0]


def test_partial_success_keeps_valid_days():
    r = parse_message("01.12.2026 08:00/17:00 31.11.2026 08:00/17:00 03.12.2026 99:00/17:00")
    assert [e.work_date for e in r.entries] == [date(2026, 12, 1)]
    assert len(r.errors) == 2


def test_duplicate_date_in_one_message_last_wins():
    r = parse_message("01.12.2026 08:00/12:00 01.12.2026 08:00/17:00")
    assert len(r.entries) == 1 and r.entries[0].worked_hours == 8.0
    assert r.warnings
