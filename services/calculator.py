"""Ishlangan soatni hisoblash.

Qoida (ketish vaqtiga qarab chegirma):
    ketish <= 12:00          -> 0 soat
    12:00 < ketish <= 16:00  -> 0.5 soat
    ketish > 16:00           -> 1 soat
worked_hours = (end - start) - deduction
"""
from __future__ import annotations

from datetime import time
from typing import NamedTuple

NOON = time(12, 0)
FOUR_PM = time(16, 0)


class InvalidTimeRange(ValueError):
    """Kelish/ketish vaqti mantiqan noto'g'ri."""


class Calculation(NamedTuple):
    deduction: float
    worked_hours: float


def deduction_for(end: time) -> float:
    if end <= NOON:
        return 0.0
    if end <= FOUR_PM:
        return 0.5
    return 1.0


def _minutes(t: time) -> int:
    return t.hour * 60 + t.minute


def calculate(start: time, end: time) -> Calculation:
    if _minutes(end) <= _minutes(start):
        raise InvalidTimeRange("ketish vaqti kelish vaqtidan keyin bo'lishi kerak")
    deduction = deduction_for(end)
    worked = (_minutes(end) - _minutes(start)) / 60 - deduction
    if worked <= 0:
        raise InvalidTimeRange("chegirmadan keyin ish soati 0 dan oshmaydi")
    return Calculation(deduction=deduction, worked_hours=round(worked, 2))
