from datetime import time

import pytest

from services.calculator import InvalidTimeRange, calculate, deduction_for


@pytest.mark.parametrize(
    "start,end,deduction,worked",
    [
        ("08:00", "12:00", 0.0, 4.0),     # 12:00 ham 0 chegirma
        ("08:00", "14:00", 0.5, 5.5),
        ("08:00", "16:00", 0.5, 7.5),     # 16:00 hali 0.5
        ("08:00", "17:00", 1.0, 8.0),
        ("08:00", "20:00", 1.0, 11.0),
        ("08:00", "12:01", 0.5, 3.52),    # chegara: 12:01 -> 0.5
        ("08:00", "16:01", 1.0, 7.02),    # chegara: 16:01 -> 1
        ("08:00", "11:30", 0.0, 3.5),
    ],
)
def test_examples(start, end, deduction, worked):
    s, e = (time.fromisoformat(x) for x in (start, end))
    r = calculate(s, e)
    assert r.deduction == deduction
    assert r.worked_hours == worked


@pytest.mark.parametrize(
    "end,expected",
    [("09:00", 0.0), ("12:00", 0.0), ("12:01", 0.5), ("16:00", 0.5), ("16:01", 1.0), ("23:59", 1.0)],
)
def test_deduction_boundaries(end, expected):
    assert deduction_for(time.fromisoformat(end)) == expected


@pytest.mark.parametrize("start,end", [("08:00", "08:00"), ("10:00", "09:00"), ("20:00", "08:00")])
def test_end_not_after_start(start, end):
    with pytest.raises(InvalidTimeRange):
        calculate(time.fromisoformat(start), time.fromisoformat(end))


def test_deduction_eats_all_hours():
    with pytest.raises(InvalidTimeRange):
        calculate(time(15, 50), time(16, 0))  # 10 daqiqa - 0.5 soat <= 0
