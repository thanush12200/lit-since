from datetime import date, datetime

import pytest

from pipeline.nights import moonless, moonlight, morning_of, nights, seen_at


@pytest.mark.parametrize("day", [date(2012, 2, 21), date(2019, 2, 4), date(2026, 2, 17), date(2027, 1, 7), date(2027, 2, 6)])
def test_new_moons_are_dark(day):
    assert moonlight(day) < 0.02


@pytest.mark.parametrize("day", [date(2016, 12, 13), date(2019, 5, 18), date(2026, 12, 24)])
def test_full_moons_are_bright(day):
    assert moonlight(day) > 0.97


def test_moonless_nights_keep_away_from_the_full_moon():
    december = nights(date(2026, 12, 1), date(2026, 12, 31))
    dark = [d for d in december if moonless(d)]
    assert date(2026, 12, 9) in dark
    assert not any(date(2026, 12, 19) <= d <= date(2026, 12, 28) for d in dark)
    assert 18 <= len(dark) <= 23


def test_the_night_named_25_december_was_seen_early_on_the_26th():
    assert morning_of(date(2026, 12, 25)) == date(2026, 12, 26)
    assert seen_at(date(2026, 12, 25)) == datetime(2026, 12, 26, 1, 30)


def test_nights_includes_both_ends():
    assert nights(date(2024, 2, 28), date(2024, 3, 1)) == [
        date(2024, 2, 28),
        date(2024, 2, 29),
        date(2024, 3, 1),
    ]
    assert nights(date(2024, 1, 1), date(2024, 1, 20), step=7) == [
        date(2024, 1, 1),
        date(2024, 1, 8),
        date(2024, 1, 15),
    ]
