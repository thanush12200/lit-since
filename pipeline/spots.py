"""The light of every place: the brightest box of 9 x 9 cells near it, and the number of that light.

Some positions are wrong by a few kilometres, and many small towns lie on the slope of a large one.
The brightest box near a place is then the light of another town, see `find`.
"""

from collections.abc import Callable
from math import cos, radians

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from .near import KM, Around, distance
from .pictures import CELL, INDIA, Window, light
from .spelling import LANGUAGES

BOX = 9  # cells, about 4.4 km
REACH = 3  # km from a place to the middle of its box
WAY = 26  # cells: how far away the top of a light is searched
BELT = 32  # rows
UNCOUNTED = 10_000  # people of a place that has no number: a small town
STILL = 0.9  # a light stays as long as it has this share of the light of the best cell
FIRST_FAR = 100_000  # from here on numbers mean lights far from any town, see pipeline.lights
FOLLOWED = 1.3  # nW/cm2/sr: under this, a town is too dark to follow through the years


def find(grey: np.ndarray, lat: float, lon: float, places: Around, window: Window = INDIA) -> tuple[int, int, float]:
    """Column, row and light of the brightest box near a place.

    If the light still rises beyond these few kilometres, and one of the other places lives nearer to its
    top, it is the light of that place. Then this one gets the brightest top near it, or the box around it.
    """
    column, row = window.cell(lat, lon)
    boxes = _boxes(grey, column, row, WAY)
    steps = np.arange(-WAY, WAY + 1) * CELL * KM
    far = np.hypot(steps[:, None], steps * cos(radians(lat)))
    here = np.where(far <= REACH, boxes - far * 1e-6, -1)  # of two equal boxes the nearer one
    tops = sliding_window_view(np.pad(boxes, 2, constant_values=-1), (5, 5)).max(axis=(2, 3)) == boxes

    y, x = _highest(here)
    if not tops[y, x]:
        up, along = _uphill(boxes, y, x)
        top = dict(zip(("lat", "lon"), window.place(column + along - WAY, row + up - WAY), strict=True))
        own = distance(top, {"lat": lat, "lon": lon})
        if places(top["lat"], top["lon"], min(REACH, own - 0.1)):
            y, x = _highest(np.where(tops, here, -1)) if (tops & (far <= REACH)).any() else (WAY, WAY)
    return column + x - WAY, row + y - WAY, float(boxes[y, x])


def box(grey: np.ndarray, column: int, row: int) -> float:
    """The mean light of the box around a cell. At the edge of the picture the box is smaller."""
    half = BOX // 2
    cells = light(grey[max(0, row - half) : row + half + 1, max(0, column - half) : column + half + 1])
    return float(np.nan_to_num(cells).mean(dtype=float))


def _boxes(grey: np.ndarray, column: int, row: int, reach: int = 0) -> np.ndarray:
    """The mean light of the box around every cell up to `reach` cells away."""
    reach += BOX // 2
    cells = np.nan_to_num(light(grey[row - reach : row + reach + 1, column - reach : column + reach + 1]))
    return sliding_window_view(cells, (BOX, BOX)).mean(axis=(2, 3), dtype=float)


def _highest(values: np.ndarray) -> tuple[int, int]:
    y, x = np.unravel_index(values.argmax(), values.shape)
    return int(y), int(x)


def _uphill(boxes: np.ndarray, y: int, x: int) -> tuple[int, int]:
    """The top that a walk uphill reaches, in steps of up to two cells."""
    while True:
        first, left = max(y - 2, 0), max(x - 2, 0)
        up, along = _highest(boxes[first : y + 3, left : x + 3])
        if boxes[first + up, left + along] <= boxes[y, x]:
            return y, x
        y, x = first + up, left + along


def number(
    places: list[dict],
    grey: np.ndarray,
    last: dict,
    window: Window = INDIA,
    shut: Callable[[float, float], bool] = lambda lat, lon: False,
) -> tuple[list[dict], int]:
    """The lights of all places, and the first number that was never used. Adds `light` to every place.

    Places whose boxes meet share one light: the brightest of them, with the name that people know best. A
    number always means the same cell, because the river of a light is named after it. So a light of the
    last file stays as long as it is nearly as bright as the best one now, and never moves.

    `shut` says where barracks, a prison or a nuclear site stands. Such a light is not that of the town
    beside it, which then gets the box around its own position.
    """
    near, found = Around(places, lambda place: (place["lat"], place["lon"])), []
    for place in places:
        x, y, bright = find(grey, place["lat"], place["lon"], near, window)
        if shut(*window.place(x, y)):
            x, y = window.cell(place["lat"], place["lon"])
            bright = _boxes(grey, x, y).item()
        found.append((x, y, bright, place))
    found.sort(key=lambda one: (-one[2], one[3]["id"]))
    old = last.get("lights", ())
    before = np.array([(one["x"], one["y"]) for one in old], int).reshape(-1, 2)
    lights, cells = [], np.empty((0, 2), int)
    for x, y, bright, place in found:
        shared = meeting(cells, x, y)
        if not shared:
            known = None
            for one in meeting(before, x, y):
                cell = tuple(before[one].tolist())
                still = _boxes(grey, *cell).item()
                allowed = cell == (x, y) or not shut(*window.place(*cell))
                if still >= STILL * bright and allowed and not meeting(cells, *cell):
                    known, (x, y), bright = old[one]["id"], cell, still
                    break
            shared = [len(lights)]
            lights.append({"id": known, "x": x, "y": y, "light": round(bright, 2), "places": []})
            cells = np.vstack([cells, (x, y)])
        lights[shared[0]]["places"].append(place)

    free = last.get("next_light", 0)
    lights.sort(key=lambda one: (one["y"] // BELT, one["x"]))  # neighbours have similar numbers: smaller files
    for one in lights:
        if one["id"] is None:
            one["id"], free = free, free + 1
        one["lat"], one["lon"] = (round(degrees, 4) for degrees in window.place(one["x"], one["y"]))
        one["places"].sort(key=lambda place: (-_fame(place), place["id"]))
        one |= {"state": one["places"][0]["state"], "name": one["places"][0]["name"]}
        for place in one["places"]:
            place["light"] = one["id"]
        one["places"] = [place["id"] for place in one["places"]]
    return sorted(lights, key=lambda one: one["id"]), free


def _fame(place: dict) -> int:
    """How well people know a place: its size, three times as much if it is a town and for each other language."""
    signs = [place.get("kind") in ("city", "town"), *(place.get(language) for language in LANGUAGES)]
    return (place["people"] or UNCOUNTED) * 3 ** sum(map(bool, signs))


def meeting(cells: np.ndarray, x: int, y: int) -> list[int]:
    """Which boxes have a cell in common with the box at x, y. The nearest comes first."""
    far = np.abs(cells - (x, y)).max(axis=1)
    return [int(one) for one in np.argsort(far, kind="stable")[: (far < BOX).sum()]]
