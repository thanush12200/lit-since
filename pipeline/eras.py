"""The light of 2012-14 and of 2024-26, and the amber and white map.

python -m pipeline.eras                all steps
python -m pipeline.eras light          the light of both periods for India, and how sure it is
python -m pipeline.eras around         the same for the countries around it, with fewer nights
python -m pipeline.eras map            the files for the website
"""

import io
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from functools import partial

import numpy as np
from PIL import Image

from pipeline.mapfiles import AROUND, WIDE, halve, keep, make_map, pieces, shrink
from pipeline.middle import EARLY, LATE, SATELLITE, STRIP, middle, pick, pile
from pipeline.paths import work
from pipeline.pictures import INDIA, Window, to_grey
from pipeline.steady import steady_factor

PERIODS = {"early": EARLY, "late": LATE}
PARTS = {"all": slice(None), "odd": slice(0, None, 2), "even": slice(1, None, 2)}  # of the nights
# West, south, east, north. The first one is the whole picture, with the neighbours of India.
BOXES = {
    "window": (67.5, 4.5, 99.0, 38.25),
    "Bihar": (84.6, 25.5, 86.2, 26.5),
    "Tamil Nadu": (77.5, 9.0, 79.5, 11.5),
    "north Karnataka": (76.0, 14.8, 77.4, 15.8),
}


def agreement(then: np.ndarray, now: np.ndarray, halves: list[tuple[np.ndarray, np.ndarray]], times: float = 1) -> dict:
    """What a box shows, and how often one half of the nights calls a cell new and the other half does not.

    New is under 0.5 before and 1.3 or more now. The other half clearly disagrees with 0.8 or more
    before, or with less than 0.8 now. `times` puts the early light on the scale of today.
    """
    bright = dark = disagree = 0
    new = every = 0.0
    for top in range(0, len(then), STRIP):
        rows = slice(top, top + STRIP)
        before, today = (np.nan_to_num(np.asarray(part[rows], np.float32)) for part in (then, now))
        before = before * times
        bright += np.count_nonzero(today >= 1.3)
        dark += np.count_nonzero((today >= 1.3) & (before < 0.5))
        new += np.maximum(today - before, 0).sum(dtype=float)
        every += today.sum(dtype=float)
        (then_1, now_1), (then_2, now_2) = ((a[rows] * times, b[rows]) for a, b in halves)
        for a, b, other_a, other_b in ((then_1, now_1, then_2, now_2), (then_2, now_2, then_1, now_1)):
            disagree += np.count_nonzero((a < 0.5) & (b >= 1.3) & ((other_a >= 0.8) | (other_b < 0.8)))
    return {
        "bright_cells": int(bright),
        "dark_then": round(float(dark / bright), 4),
        "new_light": round(float(new / every), 4),
        "halves_disagree": round(float(disagree / bright), 4),
    }


def proof(told: dict) -> str:
    """One line for each box. Two halves of the nights may disagree about less than 1 in 100 bright cells."""
    lines = []
    for name, box in told["measured"].items():
        verdict = "good" if box["halves_disagree"] < 0.01 else "too many"
        lines.append(
            f"{name}: halves disagree in {box['halves_disagree']:.2%} of {box['bright_cells']:,} bright cells ({verdict}), "
            f"{box['dark_then']:.0%} of them were dark then, {box['new_light']:.0%} of the light is new, "
            f"{told['drawn'][name]['new_light']:.0%} as the map draws it"
        )
    return "\n".join(lines)


def make_light(name: str, window: Window = INDIA) -> None:
    """Writes the light of one period as a picture, and for the proof as numbers, also by odd and by even nights."""
    folder = work() / "eras"
    folder.mkdir(parents=True, exist_ok=True)
    spread, chosen = pick(PERIODS[name], window)
    pictures = pile(chosen, window)
    found = {part: middle(pictures, nights) for part, nights in PARTS.items()}
    days = {"spread": np.array(spread, "datetime64[D]"), "chosen": np.array(chosen, "datetime64[D]")}
    np.savez(folder / f"{name}.npz", **days, **found)
    grey = np.concatenate([to_grey(rows) for rows in np.array_split(found["all"], 32)])  # small in memory
    file = io.BytesIO()
    Image.fromarray(grey).save(file, "PNG")
    keep(folder / f"{name}.png", file.getvalue())


def make_proof(window: Window = INDIA) -> dict:
    """Writes what is known about the light of both periods, and how sure it is."""
    folder = work() / "eras"
    found = {}
    for name in PERIODS:
        with np.load(folder / f"{name}.npz") as file:
            found[name] = dict(file)

    steady = steady_factor(*(found[name]["spread"].tolist() for name in PERIODS))
    drawn, measured = {}, {}
    for box, (west, south, east, north) in BOXES.items():
        (left, top), (right, bottom) = window.cell(north, west), window.cell(south, east)
        then, now = ([found[name][part][top:bottom, left:right] for part in PARTS] for name in PERIODS)
        halves = list(zip(then[1:], now[1:], strict=True))
        drawn[box] = agreement(then[0], now[0], halves, steady["factor"])
        measured[box] = agreement(then[0], now[0], halves)
    told = {
        "made": date.today().isoformat(),
        "satellite": SATELLITE,
        **{name: found[name]["chosen"].astype(str).tolist() for name in PERIODS},
        "spread": {name: found[name]["spread"].astype(str).tolist() for name in PERIODS},
        "steady": steady,
        "drawn": drawn,
        "measured": measured,
    }
    keep(folder / "eras.json", json.dumps(told, indent=1).encode())
    for name in PERIODS:
        (folder / f"{name}.npz").unlink()  # 330 MB, and of no use without the other one
    print(proof(told))
    return told


def make_around() -> None:
    """The light around India, in cells of 8 x 8, from every sixth of the spread nights."""
    folder = work() / "eras"
    known = json.loads((folder / "eras.json").read_text())
    wide = {}
    for name in PERIODS:
        nights = [date.fromisoformat(night) for night in known["spread"][name]][2::6]
        wide[name] = np.zeros((AROUND.height // WIDE, AROUND.width // WIDE), np.float32)
        for piece in pieces():
            small = halve(shrink(middle(pile(nights, piece)), WIDE // 2))
            row, column = (piece.row - AROUND.row) // WIDE, (piece.column - AROUND.column) // WIDE
            wide[name][row : row + small.shape[0], column : column + small.shape[1]] = small
    file = io.BytesIO()
    np.savez_compressed(file, **wide)
    keep(folder / "around.npz", file.getvalue())


STEPS = {
    "light": [*(partial(make_light, name) for name in PERIODS), make_proof],
    "around": [make_around],
    "map": [make_map],
}

if __name__ == "__main__":
    # Each piece of work gets a new process: the memory of the one before it would not all come back.
    with ProcessPoolExecutor(1, max_tasks_per_child=1) as process:
        for step in sys.argv[1:] or STEPS:
            for piece in STEPS[step]:
                process.submit(piece).result()
