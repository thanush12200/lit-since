"""How much brighter places look today that did not grow.

Old cities in rich countries had all their street lights long before 2012, and still most of them look
brighter in 2024-26. The light of 2012-14 is put on the scale of today with this factor before the two
periods are compared, so that the map paints less white where little has changed.
"""

from datetime import date
from statistics import median

import numpy as np

from pipeline.middle import middle, pile
from pipeline.pictures import CAP, Window

# None of them is among the fast-growing cities. They still range from 1.0 to 1.4: see docs/measurements.md
PLACES = {
    "Osaka": (34.69, 135.50),
    "Nagoya": (35.17, 136.91),
    "Fukuoka": (33.59, 130.40),
    "Madrid": (40.42, -3.70),
    "Seville": (37.39, -5.98),
    "Atlanta": (33.75, -84.39),
    "Seoul": (37.55, 126.99),
    "Taichung": (24.15, 120.67),
}
REACH = 128  # cells on every side, about 60 km


def growth(then: np.ndarray, now: np.ndarray) -> float:
    """The usual ratio of the light of a cell between two periods.

    Cells are picked by the light of both periods together. Picked by one of them, every cell that was
    bright by chance would seem to fade. Cells near the upper limit of the pictures cannot be compared.
    """
    then, now = np.asarray(then, np.float32), np.asarray(now, np.float32)
    both = np.sqrt(then * now)
    fit = (both >= 2) & (np.maximum(then, now) < 0.9 * CAP)
    return float(np.median(now[fit] / then[fit]))


def steady_factor(early: list[date], late: list[date]) -> dict:
    """The factor for the light of the early nights, and what each place says."""
    found = {}
    for name, (lat, lon) in PLACES.items():
        window = Window.around(lat, lon, REACH)
        found[name] = round(growth(middle(pile(early, window)), middle(pile(late, window))), 3)
    return {"factor": round(median(found.values()), 3), "places": found}
