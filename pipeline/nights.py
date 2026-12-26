"""Dates of nights, and how much moonlight they had.

NASA names a night after its evening. The satellites pass over India at about half past one, so the
night of 25 December was seen early on the 26th.
"""

from datetime import date, datetime, time, timedelta
from math import cos, pi

NEW_MOON = datetime(2000, 1, 6, 18, 14)
LUNAR_MONTH = timedelta(days=29.530588853)
INDIA_TIME = timedelta(hours=5, minutes=30)


def nights(first: date, last: date, step: int = 1) -> list[date]:
    return [first + timedelta(days) for days in range(0, (last - first).days + 1, step)]


def morning_of(night: date) -> date:
    return night + timedelta(1)


def seen_at(night: date) -> datetime:
    """About when the satellites passed, in Indian time."""
    return datetime.combine(morning_of(night), time(1, 30))


def moonlight(night: date) -> float:
    """The lit share of the moon when the satellites passed, from 0 to 1."""
    months = (seen_at(night) - INDIA_TIME - NEW_MOON) / LUNAR_MONTH
    return (1 - cos(2 * pi * months)) / 2


def moonless(night: date) -> bool:
    """False for the five nights before and after a full moon, when faint lights are lost."""
    return moonlight(night) < 0.75
