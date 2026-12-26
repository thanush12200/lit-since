"""Bright lights far from any town: `python -m pipeline.lights`.

Something stands there: a factory, a mine, a harbour, a temple. work/lights.json lists all of them that
may be shown, with their light now and in 2012-14 and with what the map has beside them. Nobody has
checked yet what most of them are, so this file is never published. Run eras, osm and towns first.
"""

import json
from collections.abc import Callable
from datetime import date

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from PIL import Image

from .near import Around, distance
from .osm import closed, state_of, write
from .paths import work
from .pictures import INDIA, Window, light
from .spots import BOX, FIRST_FAR, meeting

ALONE = 5  # km to the next place of towns.json, and to the light of that place
LEAST = 1.5  # nW/cm2/sr in the box: three times open land. The year of a fainter light cannot be told
LARGE = 50_000  # people of a town that others may know
BESIDE = 3  # km from a light to the edge of a site
SHOWN = 5  # sites beside a light
STRIP = 512  # rows, to stay small in memory


def tops(grey: np.ndarray) -> list[tuple[int, int, float]]:
    """Column, row and light of every box that outshines all boxes it meets. The brightest comes first."""
    rim = BOX // 2 + BOX - 1
    wide, found = np.pad(grey, rim), []
    for top in range(0, len(grey), STRIP):
        boxes = _both_ways(np.nan_to_num(light(wide[top : top + STRIP + 2 * rim])), BOX, np.mean)
        highest = _both_ways(boxes, 2 * BOX - 1, np.max)
        middle = boxes[BOX - 1 : 1 - BOX, BOX - 1 : 1 - BOX]
        for y, x in np.argwhere((middle == highest) & (middle >= LEAST)).tolist():
            found.append((x, top + y, float(middle[y, x])))
    found.sort(key=lambda one: -one[2])
    cells, kept = np.empty((0, 2), int), []
    for x, y, bright in found:  # a flat top has several cells
        if not meeting(cells, x, y):
            cells = np.vstack([cells, (x, y)])
            kept.append((x, y, bright))
    return kept


def _both_ways(cells: np.ndarray, size: int, what: Callable) -> np.ndarray:
    for axis in (0, 1):
        cells = what(sliding_window_view(cells, size, axis=axis), axis=-1)
    return cells


def find(
    late: np.ndarray,
    early: np.ndarray,
    factor: float,
    places: list[dict],
    sites: list[dict],
    last: dict,
    window: Window = INDIA,
) -> tuple[list[dict], int]:
    """The lights far from all places, and the first number that was never used.

    `factor` puts the light of 2012-14 on the scale of today. A light in the same cell as in the last
    file keeps its number.
    """
    everywhere = Around(places, lambda one: (one["lat"], one["lon"]))
    large = [place for place in places if place.get("people", 0) >= LARGE]
    map_of_sites = Around(sites, lambda one: (one["lat"], one["lon"]))
    widest = max((_half(site) for site in sites), default=0)
    before = {(one["x"], one["y"]): one["id"] for one in last.get("lights", ())}
    free, found = last.get("next_light", FIRST_FAR), []
    for x, y, bright in tops(late):
        lat, lon = window.place(x, y)
        if everywhere(lat, lon, ALONE) or closed(lat, lon):
            continue
        number = before.get((x, y))
        if number is None:
            number, free = free, free + 1
        here = {"lat": lat, "lon": lon}
        town = min(large, key=lambda one: distance(here, one), default=None)
        beside = [(_to_edge(here, site), site) for _, site in map_of_sites(lat, lon, BESIDE + widest)]
        found.append(
            {
                "id": number,
                "x": x,
                "y": y,
                "lat": round(lat, 4),
                "lon": round(lon, 4),
                "light": round(bright, 2),
                "before": round(factor * _box(early, x, y), 2),
                "state": state_of(lat, lon) or _nearest(everywhere, here)["state"],
                "town": town["name"] if town else "",
                "km": round(distance(here, town)) if town else 0,
                "near": [
                    {key: site[key] for key in ("osm", "kind", "name", "operator")} | {"km": round(km, 1)}
                    for km, site in sorted(beside, key=lambda one: one[0])[:SHOWN]
                    if km <= BESIDE
                ],
            }
        )
    return found, free


def _box(grey: np.ndarray, x: int, y: int) -> float:
    half = BOX // 2
    cells = light(grey[max(0, y - half) : y + half + 1, max(0, x - half) : x + half + 1])
    return float(np.nan_to_num(cells).mean(dtype=float))


def _nearest(everywhere: Around, here: dict) -> dict:
    km = 50
    while not (found := everywhere(here["lat"], here["lon"], km)):
        km *= 2
    return found[0][1]


def _half(site: dict) -> float:
    """How far the edge of a site can be from its middle, in km."""
    west, south, east, north = site["box"]
    return distance(site, {"lat": south, "lon": west}) + distance(site, {"lat": north, "lon": east})


def _to_edge(here: dict, site: dict) -> float:
    west, south, east, north = site["box"]
    edge = {"lat": min(max(here["lat"], south), north), "lon": min(max(here["lon"], west), east)}
    return distance(here, edge)


def main() -> None:
    folder = work()
    eras = json.loads((folder / "eras" / "eras.json").read_text())
    late, early = (np.asarray(Image.open(folder / "eras" / f"{name}.png")) for name in ("late", "early"))
    towns = json.loads((folder / "towns.json").read_text())
    sites = json.loads((folder / "osm" / "sites.json").read_text())["sites"]
    file = folder / "lights.json"
    last = json.loads(file.read_text()) if file.exists() else {}
    # The light of a town can stand some km from its name on the map
    places = towns["places"] + [{**one, "people": 0} for one in towns["lights"]]
    found, free = find(late, early, eras["steady"]["factor"], places, sites, last)
    nights = {"first": eras["late"][0], "last": eras["late"][-1], "nights": len(eras["late"])}
    write(file, {"made": date.today().isoformat(), "late": nights, "next_light": free, "lights": found})
    new = sum(one["light"] >= 4 * one["before"] for one in found)
    print(f"{len(found)} lights far from any town, {new} of them at least four times as bright as in 2012-14")


if __name__ == "__main__":
    main()
