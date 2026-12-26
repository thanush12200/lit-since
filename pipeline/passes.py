"""Where two passes of a satellite meet in a picture.

A satellite sees India in two or three strips, one orbit after the other. Moonlight, angle and
clouds jump at the seam between two strips. The seam is a copy of the satellite's track over the
ground, and after 16 days it is back at the same place, so it can be calculated. Two satellites
have their seams at different places: where one cannot be trusted, the other one can.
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


def seam(satellite: str, night: date, lat: np.ndarray) -> np.ndarray:
    """The longitude of a seam at these latitudes. The others lie SPACING degrees further on, all around the Earth."""
    along = np.arcsin(np.sin(np.radians(lat)) / np.sin(TILT))
    lean = np.degrees(np.arctan2(-np.cos(TILT) * np.sin(along), np.cos(along)) + along * TURN)
    return SEAM[satellite] + SHIFT * (night - FIRST).days + lean


def away_from_seam(satellite: str, night: date, lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """Degrees of longitude from a place to the nearest seam of a satellite, at most half of SPACING."""
    east = (lon - seam(satellite, night, lat)) % SPACING
    return np.minimum(east, SPACING - east).astype(np.float32)


def trust(away: np.ndarray) -> np.ndarray:
    """How much to trust a satellite: 0 at its seam, 1 from three degrees away."""
    share = np.clip((away - 0.4) / 2.6, 0, 1)
    return share * share * (3 - 2 * share)
