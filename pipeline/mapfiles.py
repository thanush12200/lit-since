"""The files of the amber and white map.

Every picture holds two maps, one above the other: the light then and the light now. The website
draws the smaller of the two in amber and the rest of the light now in white.
"""

import io
import json
from bisect import bisect_right
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import numpy as np
from PIL import Image

from pipeline.paths import site, work
from pipeline.pictures import CELL, INDIA, Window, light

# 39.9 to 125.4 E, 60.2 N to 15.2 S, in blocks of NASA's cells that fit those of INDIA
AROUND = Window(50048, 6784, 19456, 17152)
WIDE = 8  # NASA's cells in one cell of the picture around India
TILE, BORDER = 512, 2
STRIP = 512  # rows held in memory at once
NOTHING = 0.5  # less light than this is the glow of the ground, or noise
RIM = 1.6  # degrees of India in the wide picture. The website blends it with India's own over one degree
LARGEST = {"around": 430_000, "india": 370_000, "fine": 1_300_000, "tiles": 45_000}  # bytes
QUALITIES = range(1, 81)  # above 80 the files grow fast and the eye sees no difference


def pieces() -> Iterator[Window]:
    """What lies around India, in pieces that the server can send."""
    top, bottom = INDIA.row - AROUND.row, AROUND.row + AROUND.height - INDIA.row - INDIA.height
    left, right = INDIA.column - AROUND.column, AROUND.column + AROUND.width - INDIA.column - INDIA.width
    quarter = AROUND.width // 4
    for row, height in ((AROUND.row, top), (INDIA.row + INDIA.height, bottom)):
        for place in range(4):
            yield Window(AROUND.column + place * quarter, row, quarter, height)
    yield Window(AROUND.column, INDIA.row, left, INDIA.height)
    yield Window(INDIA.column + INDIA.width, INDIA.row, right, INDIA.height)


def shrink(value: np.ndarray, by: int) -> np.ndarray:
    """Light in cells that are `by` times wider and higher.

    The root of the mean of the squares: a plain average fades the lamp of a village to nothing, and
    the brightest cell of each block would make the big cities swell.
    """
    small = []
    for top in range(0, len(value), STRIP):
        part = np.nan_to_num(np.asarray(value[top : top + STRIP], np.float32))
        blocks = part.reshape(len(part) // by, by, -1, by)
        small.append(np.sqrt(np.square(blocks).mean(axis=(1, 3))))
    return np.concatenate(small)


def halve(value: np.ndarray) -> np.ndarray:
    """A plain average of 2 x 2 cells, which keeps the brightness of a region."""
    return value.reshape(len(value) // 2, 2, -1, 2).mean(axis=(1, 3))


def shade(value: np.ndarray) -> np.ndarray:
    """Light as one of 256 greys. NASA's own table has gaps in the dark that this formula fills."""
    return np.clip(np.round(159.3 * np.log10(np.asarray(value, np.float64) + 1) + 0.5), 0, 255).astype(np.uint8)


def pack(then: np.ndarray, now: np.ndarray) -> np.ndarray:
    return np.vstack([shade(then), shade(now)])


def tile(then: np.ndarray, now: np.ndarray, row: int, column: int) -> np.ndarray:
    """One tile at full detail. The border repeats two cells of the neighbours, so that no seam shows."""
    top, left, size = row * TILE - BORDER, column * TILE - BORDER, TILE + 2 * BORDER
    above, before = max(-top, 0), max(-left, 0)  # outside the map there is nothing to repeat
    halves = []
    for value in (then, now):
        part = value[top + above : top + size, left + before : left + size]
        half = np.zeros((size, size), np.float32)
        half[above : above + part.shape[0], before : before + part.shape[1]] = np.nan_to_num(part)
        halves.append(half)
    return pack(*halves)


def squeeze(picture: np.ndarray, most: int) -> bytes:
    """A WebP file in the best quality that needs no more than `most` bytes."""

    def webp(quality: int) -> bytes:
        file = io.BytesIO()
        Image.fromarray(picture).save(file, "WEBP", quality=quality, method=6)
        return file.getvalue()

    fitting = bisect_right(QUALITIES, most, key=lambda quality: len(webp(quality)))
    if not fitting:
        raise ValueError(f"no quality squeezes this picture into {most} bytes")
    return webp(QUALITIES[fitting - 1])


def keep(path: Path, content: bytes) -> None:
    """Writes a file in one step, because other programs may be reading the old one."""
    part = path.with_suffix(".part")
    part.write_bytes(content)
    part.replace(path)


def scaled(file: Path, times: float) -> np.ndarray:
    """The light in a picture, times a factor. All rows at once would need 1 GB."""
    grey = np.asarray(Image.open(file))
    value = np.empty(grey.shape, np.float16)
    for top in range(0, len(grey), STRIP):
        value[top : top + STRIP] = light(grey[top : top + STRIP]) * times
    return value


def make_map() -> dict:
    """Writes the pictures, the tiles and the list that describes them."""
    source, folder = work() / "eras", site() / "map"
    (folder / "tiles").mkdir(parents=True, exist_ok=True)
    known = json.loads((source / "eras.json").read_text())
    scale = {"early": known["steady"]["factor"], "late": 1}

    full, india, around = [], [], []
    with np.load(source / "around.npz") as outside:
        for name, times in scale.items():
            value = scaled(source / f"{name}.png", times)
            full.append(value)
            india.append(shrink(value, 4))
            wide = outside[name] * times
            row, column = (INDIA.row - AROUND.row) // WIDE, (INDIA.column - AROUND.column) // WIDE
            inside = halve(india[-1])
            rim = round(RIM / CELL / WIDE)
            inside[rim:-rim, rim:-rim] = 0  # nobody sees it here, and it would be a third of the file
            wide[row : row + INDIA.height // WIDE, column : column + INDIA.width // WIDE] = inside
            around.append(wide)

    pictures = []
    fine = [shrink(value, 2) for value in full]
    for name, window, halves in (("around", AROUND, around), ("india", INDIA, india), ("fine", INDIA, fine)):
        keep(folder / f"{name}.webp", squeeze(pack(*halves), LARGEST[name]))
        edges = {"west": window.west, "north": window.north, "east": window.east, "south": window.south}
        height, width = halves[0].shape
        pictures.append({"name": name, "file": f"{name}.webp", **edges, "width": width, "height": height})

    rows, columns = INDIA.height // TILE, INDIA.width // TILE
    empty = []
    for row in range(rows):
        for column in range(columns):
            place = slice(row * TILE, (row + 1) * TILE), slice(column * TILE, (column + 1) * TILE)
            file = folder / "tiles" / f"{row}-{column}.webp"
            if any((value[place] >= NOTHING).any() for value in full):
                keep(file, squeeze(tile(*full, row, column), LARGEST["tiles"]))
            else:
                empty.append(file.stem)
                file.unlink(missing_ok=True)

    told = {
        "made": date.today().isoformat(),
        **{name: {"first": min(known[name]), "last": max(known[name]), "nights": len(known[name])} for name in scale},
        "pictures": pictures,
        "tiles": {
            "folder": "tiles",
            "size": TILE,
            "columns": columns,
            "rows": rows,
            "west": INDIA.west,
            "north": INDIA.north,
            "degrees": TILE * CELL,
            "empty": empty,
        },
    }
    keep(folder / "map.json", json.dumps(told, indent=1).encode())
    return told
