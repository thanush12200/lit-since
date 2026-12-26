"""The usual light of a period, made of many nights.

One night is noise: clouds, haze, boats, and the side from which the satellite looks. So a period is
made of about 70 moonless nights in the dry seasons of three years, all from Suomi NPP, the only
satellite that saw both 2012 and 2024.
"""

import tempfile
from collections.abc import Callable
from datetime import date
from itertools import pairwise

import numpy as np

from pipeline.nights import moonless, moonlight, nights
from pipeline.paths import work
from pipeline.pictures import INDIA, SATELLITES, NoAnswer, NoPicture, Window, fetch, fresh, light

SATELLITE = "SNPP"
EARLY, LATE = (2012, 2013, 2014), (2024, 2025, 2026)
NIGHTS = 33
APART = 5  # nights: after that, NASA's picture has a new look in it
TUESDAY = 1
STRIP = 128  # rows held in memory at once


def dry(night: date) -> bool:
    """The dry season, without the weeks of Diwali and Chhath, when the north shines twice as bright."""
    return night.month <= 4 or (night.month, night.day) > (11, 20)


def path_gap(night: date, other: date) -> int:
    """How differently the satellite saw a town on two nights: 0 is the same side, 8 is the most.

    Suomi NPP flies the same path again after 16 nights and 227 orbits. From one night to the next,
    its path moves by 3/16 of the gap between two orbits.
    """
    steps = 3 * (night - other).days % 16
    return min(steps, 16 - steps)


def dark(year: int) -> list[date]:
    """The nights of a year that can show faint lights."""
    first, last = SATELLITES[SATELLITE]
    return [n for n in nights(date(year, 1, 1), date(year, 12, 31)) if first <= n <= last and dry(n) and moonless(n)]


def choose(years: tuple[int, ...], accept: Callable[[date], bool] = lambda night: True) -> list[date]:
    """33 nights of a period, always the same ones.

    Every year gives the same number, spread over its dry months. From each stretch of nights comes
    the one whose path was used least so far, so that both periods see a town from the same sides.
    """
    chosen: list[date] = []
    each = NIGHTS // len(years)
    for year in years:
        possible = dark(year)
        for part in range(each):
            stretch = possible[part * len(possible) // each : (part + 1) * len(possible) // each]
            crowd = {night: sum(max(0, 2 - path_gap(night, other)) for other in chosen) for night in stretch}
            for night in sorted(stretch, key=lambda night: (crowd[night], moonlight(night))):
                if (not chosen or (night - chosen[-1]).days >= APART) and accept(night):
                    chosen.append(night)
                    break
            else:
                raise RuntimeError(f"{SATELLITE} has too few usable pictures in {year}")
    return chosen


def get(night: date, window: Window) -> np.ndarray:
    return fetch(SATELLITE, night, window, folder=work() / "nasa")


def usable(night: date, window: Window = INDIA) -> bool:
    try:
        picture = get(night, window)
    except NoAnswer:  # that would choose other nights whenever the server is down
        raise
    except NoPicture:
        return False
    return np.count_nonzero(picture) >= 0.95 * picture.size


def pick(years: tuple[int, ...], window: Window = INDIA) -> tuple[list[date], list[date]]:
    """The nights of a period after a look at every picture: the 33, and the 33 with all Tuesdays.

    With 33 nights, two halves of a period still disagree about too many villages in Bihar, where the
    lamps of 2012-14 were lit on one night and dark on the next. The history needs the pictures of all
    Tuesdays anyway, so these are the nights that can be added without a download.
    """
    usual = choose(years)
    tuesdays = [night for year in years for night in dark(year) if night.weekday() == TUESDAY]
    looks = sorted({*usual, *tuesdays})
    good = {night: usable(night, window) for night in looks}  # one at a time: each needs 1 GB to unpack
    spread = choose(years, lambda night: good[night] if night in good else usable(night, window))
    return spread, sorted({*spread, *(night for night in tuesdays if good[night])})


def pile(chosen: list[date], window: Window) -> np.ndarray:
    """The pictures of all nights, in a file without a name because together they are 4 GB.

    They are written as a file and only read as an array: what is written through the array would stay
    in memory.
    """
    with tempfile.TemporaryFile() as file:
        for night in chosen:
            get(night, window).tofile(file)
        file.flush()
        return np.memmap(file, np.uint8, "r", shape=(len(chosen), window.height, window.width))


def middle(pictures: np.ndarray, part: slice = slice(None)) -> np.ndarray:
    """The usual light of every cell: the mean of its nights without the brightest and the darkest sixth.

    A value that only repeats the picture before it is not a look and is left out. With `part`, only
    some of the nights count, but a repeated value is still recognised: two halves share no look.
    A cell that was never seen is nan.
    """
    result = np.empty(pictures.shape[1:], np.float16)  # exact enough, and all of India stays small
    for top in range(0, len(result), STRIP):
        above = min(top, 1)  # `fresh` looks at the neighbours too
        strip = np.asarray(pictures[:, top - above : top + STRIP + 1])
        seen = [strip[0], *(np.where(fresh(new, [old]), new, 0) for old, new in pairwise(strip))]
        values = np.sort(np.stack(seen)[part, above : above + STRIP], axis=0)  # cells without a look come first
        looks = np.count_nonzero(values, axis=0)
        cut = np.minimum((looks + 5) // 6, np.maximum(looks - 1, 0) // 2)
        lowest, highest = len(values) - looks + cut, len(values) - cut
        total = np.zeros(looks.shape, np.float32)
        for place, value in enumerate(values):
            total += np.where((place >= lowest) & (place < highest), light(value), 0)
        with np.errstate(invalid="ignore"):  # no look at all: 0 / 0
            result[top : top + STRIP] = total / (highest - lowest)
    return result
