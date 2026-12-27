from datetime import date, timedelta

import numpy as np
import pytest

from pipeline.passes import SPACING, away_from_end, away_from_seam, seam, trust

INDIA_LAT, INDIA_LON = np.meshgrid(np.arange(5, 38, 1.0), np.arange(67, 99, 0.25), indexing="ij")

# Read from the pictures: where brightness or heat jumps from one pass to the next, at 20 degrees north.
MEASURED = [
    ("NOAA20", date(2025, 10, 29), 74.2),
    ("NOAA20", date(2026, 8, 27), 89.8),
    ("NOAA20", date(2026, 12, 9), 77.2),
    ("NOAA21", date(2026, 8, 12), 82.0),
    ("NOAA21", date(2026, 10, 28), 92.8),
    ("NOAA21", date(2026, 12, 9), 89.8),
    ("SNPP", date(2025, 10, 29), 80.6),
    ("SNPP", date(2026, 10, 28), 87.0),
]


@pytest.mark.parametrize(("satellite", "night", "longitude"), MEASURED)
def test_the_seam_lies_where_the_pictures_show_it(satellite, night, longitude):
    distance = (seam(satellite, night, np.array([20.0]))[0] - longitude) % SPACING
    assert min(distance, SPACING - distance) < 0.5


def test_a_seam_leans_to_the_east_in_the_north_like_the_track_of_the_satellite():
    south, north = seam("NOAA20", date(2026, 12, 9), np.array([10.0, 30.0]))
    assert north - south == pytest.approx(5, abs=0.3)


def test_a_picture_is_not_trusted_at_its_seam_but_fully_three_degrees_away():
    night = date(2026, 12, 9)
    here = trust(away_from_seam("NOAA20", night, np.array([20.0, 20.0, 20.0]), np.array([77.3, 80.5, 74.0])))
    assert here[0] < 0.05
    assert here[1] == here[2] == 1


@pytest.mark.parametrize("other", ["NOAA21", "SNPP"])
def test_two_satellites_never_have_their_seams_at_the_same_place(other):
    for day in range(16):
        night = date(2026, 10, 1) + timedelta(day)
        first, second = (trust(away_from_seam(name, night, INDIA_LAT, INDIA_LON)) for name in ("NOAA20", other))
        assert np.maximum(first, second).min() > 0.99


# Read from the pictures of 29 June 2026: the last places in the north where a strip has data.
ENDS = [
    ("NOAA20", 52.93, 81.55),
    ("NOAA20", 50.66, 88.01),
    ("NOAA20", 47.91, 93.94),  # the next strip lies beyond it, so nothing is missing there
    ("NOAA20", 47.64, 69.03),
    ("NOAA21", 52.83, 70.24),
    ("NOAA21", 51.14, 75.09),
    ("NOAA21", 53.15, 94.48),
]


@pytest.mark.parametrize(("satellite", "lat", "lon"), ENDS)
def test_in_june_a_strip_ends_where_the_pictures_show_it(satellite, lat, lon):
    assert away_from_end(satellite, date(2026, 6, 29), np.array([lat]), np.array([lon]))[0] < 0.4


@pytest.mark.parametrize("day", range(16))
def test_no_strip_ends_above_india(day):
    solstice = date(2026, 6, 13) + timedelta(day)
    assert trust(away_from_end("NOAA20", solstice, INDIA_LAT, INDIA_LON)).min() == 1


def test_in_winter_no_strip_ends_in_the_north_of_the_picture():
    assert away_from_end("NOAA21", date(2026, 12, 26), np.full(32, 55.0), np.arange(67, 99.0)).min() > 10
