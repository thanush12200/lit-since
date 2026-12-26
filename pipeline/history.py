"""One year of India at night, one night a week: `python -m pipeline.history 2013`.

For every light it keeps a slice of each picture from west to east, the brightness, and whether the
ground was really seen. For every cell of India it keeps the middle value of the year.

The pictures do not say which cells are old values filled in under clouds. NASA measures the
temperature of the ground in the same pass, and only where the sky is clear, so a cell with a
temperature was seen.
"""

import argparse
import json
import tempfile
from collections.abc import Callable
from datetime import date
from pathlib import Path

import numpy as np
from PIL import Image

from pipeline.nights import nights
from pipeline.paths import work
from pipeline.pictures import CORRECTED, INDIA, Window, light, to_grey
from pipeline.pictures import ask as ask_nasa

SATELLITE = "SNPP"  # the only one that saw all the years
FIRST, LAST = date(2012, 1, 24), date(2026, 10, 27)
GROUND = "VIIRS_{}_L3_Land_Surface_Temp_Daily_Night"

SLICE = 48  # cells from west to east, about 23 km
SLICE_ROWS = 3
BOX = 9
BLOCK = 16
STRIP = 256  # rows that are sorted at a time, to stay small in memory
PATIENCE = {"tries": 8, "wait": 5}  # more than two minutes: a rented machine that gives up starts from zero


def weeks(year: int | None = None) -> list[date]:
    """One night a week, the Tuesdays. NASA's pictures of 15 of these 771 nights are empty."""
    return [night for night in nights(FIRST, LAST, step=7) if year in (None, night.year)]


def lights_of(folder: Path) -> np.ndarray:
    """Number, column and row of every light, one line each."""
    found: dict[int, tuple[int, int]] = {}
    for name in ("towns.json", "lights.json", "known.json"):
        if (folder / name).exists():
            for one in json.loads((folder / name).read_text())["lights"]:
                if found.setdefault(one["id"], (one["x"], one["y"])) != (one["x"], one["y"]):
                    raise ValueError(f"two lights have the number {one['id']}")
    return np.array([(number, x, y) for number, (x, y) in sorted(found.items())], np.int32).reshape(-1, 3)


def _around(picture: np.ndarray, lights: np.ndarray, rows: range, columns: range, size: int = 1) -> np.ndarray:
    """The cells around every light. `size` is 2 in a picture with cells of one kilometre."""
    y = (lights[:, 2, None] + np.array(rows)) // size
    x = (lights[:, 1, None] + np.array(columns)) // size
    return picture[y[:, :, None], x[:, None, :]]


def slices(grey: np.ndarray, lights: np.ndarray) -> np.ndarray:
    """The light from west to east through every light, as grey steps. 0 is no data."""
    half = SLICE_ROWS // 2
    cells = light(_around(grey, lights, range(-half, half + 1), range(-SLICE // 2, SLICE // 2)))
    return to_grey(_mean(cells, axis=1))


def brightness(grey: np.ndarray, lights: np.ndarray) -> np.ndarray:
    """The mean light of the box around every light, nan when more than half of it has no data."""
    cells = light(_box(grey, lights))
    return np.where(np.isnan(cells).mean(axis=(1, 2)) > 0.5, np.nan, _mean(cells, axis=(1, 2)))


def clear_share(grey: np.ndarray, clear: np.ndarray, lights: np.ndarray) -> np.ndarray:
    """How much of the box around every light was seen. `clear` has cells of one kilometre."""
    return (_box(clear, lights, 2) & (_box(grey, lights) != 0)).mean(axis=(1, 2))


def _box(picture: np.ndarray, lights: np.ndarray, size: int = 1) -> np.ndarray:
    reach = range(-(BOX // 2), BOX // 2 + 1)
    return _around(picture, lights, reach, reach, size)


def _mean(cells: np.ndarray, axis) -> np.ndarray:
    number = np.count_nonzero(~np.isnan(cells), axis=axis)
    return np.where(number, np.nansum(cells, axis=axis) / np.maximum(number, 1), np.nan)


def well_seen(share: np.ndarray) -> np.ndarray:
    """Weeks (rows) in which a light (column) was seen: a clear sky over at least half of its box.

    NASA gives no temperature for the sea. On a small island the half counts from the best week.
    """
    best = np.clip(share.max(axis=0), 0.2, 1)
    return share >= best / 2


def middle(looks: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The middle value of every cell over its looks (first axis), as a grey step, and their number."""
    looks = np.sort(looks, axis=0)  # cells without a look are 0 and come first
    number = np.count_nonzero(looks, axis=0)
    last = len(looks) - 1
    lower = np.take_along_axis(looks, (last - number // 2)[None], axis=0)[0]
    upper = np.take_along_axis(looks, np.minimum(last - (number - 1) // 2, last)[None], axis=0)[0]
    return _BETWEEN[lower, upper] * (number > 0), number


_LIGHT = light(np.arange(256))
_BETWEEN = to_grey((_LIGHT[:, None] + _LIGHT[None, :]) / 2)


def make(year: int, lights: np.ndarray, folder: Path, *, window: Window = INDIA, ask: Callable = ask_nasa) -> bool:
    """Write history/<year>.png and history/<year>.npz. False when they were finished before."""
    place = folder / "history"
    place.mkdir(parents=True, exist_ok=True)
    table, picture = place / f"{year}.npz", place / f"{year}.png"
    if picture.exists() and _finished(table, year, lights):
        return False

    cut, bright, share = [], [], []
    with tempfile.TemporaryFile(dir=place) as store:
        for night in weeks(year):
            grey, clear = _week(night, window, folder / "nasa", ask)
            cut.append(slices(grey, lights))
            bright.append(brightness(grey, lights))
            share.append(clear_share(grey, clear, lights))
            _store_looks(store, grey, clear)
            del grey, clear  # reading the next picture takes half a gigabyte for a moment
            print(f"{night} {(share[-1] >= 0.5).mean():.0%} of the lights seen", flush=True)
        value, looks = _middle_of(store, len(cut), window)

    _finish(picture, lambda file: Image.fromarray(value).save(file, "PNG"))
    results = {
        "nights": np.array(weeks(year), "datetime64[D]"),
        "lights": lights,
        "slices": np.array(cut),
        "light": np.array(bright, np.float32),
        "seen": well_seen(np.array(share)),
        "looks": looks,
    }
    _finish(table, lambda file: np.savez_compressed(file, **results))
    return True


def _finished(table: Path, year: int, lights: np.ndarray) -> bool:
    if not table.exists():
        return False
    with np.load(table) as old:
        return old["nights"].astype(object).tolist() == weeks(year) and np.array_equal(old["lights"], lights)


def _finish(path: Path, write: Callable) -> None:
    """A break leaves the old file or the new one, never half of one."""
    part = path.with_suffix(".part")
    with part.open("wb") as file:
        write(file)
    part.replace(path)


def _week(night: date, window: Window, folder: Path, ask: Callable) -> tuple[np.ndarray, np.ndarray]:
    """The lights in grey steps, and where the sky was clear, in cells of one kilometre.

    An empty picture is a week without a look. A failed download is an error, or it would stay a gap.
    """
    box = (window.west, window.south, window.east, window.north)
    where = f"{window.column}-{window.row}-{window.width}x{window.height}"
    lights, ground = CORRECTED.format(SATELLITE), GROUND.format(SATELLITE)
    size, kept = (window.width, window.height), folder / f"{lights}_{night}_{where}.png"
    grey = ask(lights, night, box, size, kept=kept, **PATIENCE)[..., 0].copy()
    size, kept = (window.width // 2, window.height // 2), folder / f"{ground}_{night}_{where}-1km.png"
    clear = ask(ground, night, box, size, kept=kept, **PATIENCE)[..., 3] > 0
    return grey, clear


def _store_looks(store, grey: np.ndarray, clear: np.ndarray) -> None:
    """Append one picture to the file, with 0 where nothing was seen."""
    for top in range(0, len(grey), STRIP):
        seen = clear[top // 2 : (top + STRIP) // 2].repeat(2, axis=0).repeat(2, axis=1)
        store.write(grey[top : top + STRIP] * seen)


def _middle_of(store, number: int, window: Window) -> tuple[np.ndarray, np.ndarray]:
    """The middle of all pictures in the file, strip by strip, and the looks behind each block."""
    value = np.zeros((window.height, window.width), np.uint8)
    looks = np.zeros((window.height // BLOCK, window.width // BLOCK), np.uint8)
    for top in range(0, window.height, STRIP):
        rows = min(STRIP, window.height - top)
        strip = np.empty((number, rows, window.width), np.uint8)
        for i in range(number):
            store.seek((i * window.height + top) * window.width)
            store.readinto(strip[i])
        value[top : top + rows], count = middle(strip)
        blocks = count.reshape(rows // BLOCK, BLOCK, window.width // BLOCK, BLOCK).mean(axis=(1, 3))
        looks[top // BLOCK : (top + rows) // BLOCK] = np.rint(blocks)
    return value, looks


if __name__ == "__main__":
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("year", type=int, choices=range(FIRST.year, LAST.year + 1))
    wanted = options.parse_args().year
    if not make(wanted, lights_of(work()), work()):
        print(f"{wanted} was finished before")
