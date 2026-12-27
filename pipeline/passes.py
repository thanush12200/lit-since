"""Where two passes of a satellite meet in a picture.

A satellite sees India in two or three strips, one orbit after the other. Moonlight, angle and
clouds jump at the seam between two strips. The seam is a copy of the satellite's track over the
ground, and after 16 days it is back at the same place, so it can be calculated. In June a strip also
ends in the north, where the night does, and the next strip begins there. Two satellites have these
lines at different places: where one cannot be trusted, the other one can.
"""

from datetime import date

import numpy as np

ORBITS, DAYS = 227, 16
SPACING = 360 * DAYS / ORBITS  # degrees between two seams at the equator
SHIFT = SPACING * 3 / 16  # degrees that a seam moves east from night to night
TILT = np.radians(98.7)  # the orbit against the equator
TURN = 101.44 / 1436.07  # how far the Earth turns while the satellite turns once

# Where a seam crossed the equator on 1 January 2026, in degrees east. Read from pictures of nine
# nights between October 2025 and December 2026, which agree within 0.4 degrees.
FIRST = date(2026, 1, 1)
SEAM = {"SNPP": 75.9, "NOAA20": 69.5, "NOAA21": 82.06}

# NASA shows the light of a strip only where the sun is ten degrees below the horizon or lower. The satellites
# cross the equator about 1:23 in the night by the sun. Read from the pictures of 29 June 2026.
DUSK = -10
SINCE_MIDNIGHT = 20.8  # degrees that the sky has turned, 15 in an hour


def _track(lat: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """How far the satellite is from the equator, and how far that has brought it to the east among the stars."""
    along = np.arcsin(np.sin(np.radians(lat)) / np.sin(TILT))
    return along, np.arctan2(-np.cos(TILT) * np.sin(along), np.cos(along))


def seam(satellite: str, night: date, lat: np.ndarray) -> np.ndarray:
    """The longitude of a seam at these latitudes. The others lie SPACING degrees further on, all around the Earth."""
    along, east = _track(lat)
    return SEAM[satellite] + SHIFT * (night - FIRST).days + np.degrees(east + along * TURN)


def away_from_seam(satellite: str, night: date, lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """Degrees of longitude from a place to the nearest seam of a satellite, at most half of SPACING."""
    east = (lon - seam(satellite, night, lat)) % SPACING
    return np.minimum(east, SPACING - east).astype(np.float32)


def away_from_end(satellite: str, night: date, lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """Degrees that the sun is above or below DUSK when the satellite passes, which is 0 where a strip ends."""
    beside = (lon - seam(satellite, night, lat)) % SPACING - SPACING / 2  # the track is half way between two seams
    hour = np.radians(SINCE_MIDNIGHT + beside) + _track(lat)[1]
    lat, summer = np.radians(lat), np.radians(-23.44) * np.cos(2 * np.pi * (night.timetuple().tm_yday + 10) / 365.25)
    sun = np.arcsin(np.sin(lat) * np.sin(summer) - np.cos(lat) * np.cos(summer) * np.cos(hour))
    return np.abs(np.degrees(sun) - DUSK).astype(np.float32)


def trust(away: np.ndarray) -> np.ndarray:
    """How much to trust a satellite: 0 at one of its lines, 1 from three degrees away."""
    share = np.clip((away - 0.4) / 2.6, 0, 1)
    return share * share * (3 - 2 * share)
