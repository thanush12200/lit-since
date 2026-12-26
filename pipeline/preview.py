"""Draws the finished map files, to look at them without the website.

    python -m pipeline.preview

Reads only what a visitor would load, so it shows what is lost in the files too.
"""

import json
from itertools import product

import numpy as np
from PIL import Image

from pipeline.paths import site, work

NIGHT, AMBER, WHITE = (4, 6, 12), (255, 137, 0), (255, 240, 224)
GROUND = 0.35  # up to this light the ground glows by itself

# West, south, east, north, and the files to draw them from
VIEWS = {
    "around": (40, -15, 125, 60, "around"),
    "india": (67.5, 4.5, 99, 38.25, "india"),
    "bihar": (83.5, 24.8, 87.5, 27.2, "tiles"),
    "karnataka": (74, 11.5, 78.6, 18.5, "tiles"),
    "kashmir": (72.5, 31, 82, 37.5, "fine"),
    "sea": (67.5, 5, 78, 20, "fine"),
}


def read(box: tuple[float, float, float, float], name: str) -> tuple[np.ndarray, np.ndarray]:
    """The light then and now inside a box."""
    west, south, east, north = box
    told = json.loads((site() / "map" / "map.json").read_text())
    if name == "tiles":
        halves, left, top, cells = _join(told["tiles"], box)
    else:
        picture = next(entry for entry in told["pictures"] if entry["name"] == name)
        halves = _halves(picture["file"])
        left, top, cells = picture["west"], picture["north"], picture["width"] / (picture["east"] - picture["west"])
    rows = slice(max(round((top - north) * cells), 0), round((top - south) * cells))
    columns = slice(max(round((west - left) * cells), 0), round((east - left) * cells))
    then, now = (10 ** ((half[rows, columns].astype(np.float32) - 0.5) / 159.3) - 1 for half in halves)
    return then, now


def _join(tiles: dict, box: tuple[float, float, float, float]) -> tuple[list[np.ndarray], float, float, float]:
    """The tiles under a box without their borders, their north-west corner, and the cells in a degree."""
    west, south, east, north = box
    size, degrees = tiles["size"], tiles["degrees"]
    rows = range(int((tiles["north"] - north) // degrees), int((tiles["north"] - south) // degrees) + 1)
    columns = range(int((west - tiles["west"]) // degrees), int((east - tiles["west"]) // degrees) + 1)
    halves = [np.zeros((len(rows) * size, len(columns) * size), np.uint8) for _ in range(2)]
    for (y, row), (x, column) in product(enumerate(rows), enumerate(columns)):
        if f"{row}-{column}" in tiles["empty"]:
            continue
        for half, part in zip(halves, _halves(f"{tiles['folder']}/{row}-{column}.webp"), strict=True):
            border = (len(part) - size) // 2
            half[y * size : (y + 1) * size, x * size : (x + 1) * size] = part[border:-border, border:-border]
    return halves, tiles["west"] + columns[0] * degrees, tiles["north"] - rows[0] * degrees, size / degrees


def _halves(file: str) -> list[np.ndarray]:
    return np.split(np.asarray(Image.open(site() / "map" / file).convert("L")), 2)


def draw(then: np.ndarray, now: np.ndarray) -> Image.Image:
    """Amber for the light that was there, white for the light that came later."""
    strength = np.log1p(np.maximum(now - GROUND, 0)) / np.log(39)
    old = (np.minimum(then, now) / np.maximum(now, 0.01))[..., None]
    colour = old * np.array(AMBER) + (1 - old) * np.array(WHITE)
    picture = np.array(NIGHT) + 1.3 * strength[..., None] ** 0.9 * colour
    return Image.fromarray(np.clip(picture, 0, 255).astype(np.uint8))


if __name__ == "__main__":
    folder = work() / "eras" / "preview"
    folder.mkdir(parents=True, exist_ok=True)
    for name, (*box, source) in VIEWS.items():
        draw(*read(tuple(box), source)).save(folder / f"{name}.png")
