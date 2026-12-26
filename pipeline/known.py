"""Places whose year is known judge the years of all other lights.

python -m pipeline.known          gives each of them a number, so that the history follows it
python -m pipeline.known check    compares the years, when the history is finished

The places and the rules by which they were chosen are in tests/known.
"""

import argparse
import json
import math
import sys
from datetime import date
from pathlib import Path

import numpy as np
from PIL import Image

from .near import Around
from .osm import CREDIT, write
from .paths import work
from .pictures import INDIA, Window
from .spots import find
from .years import BEFORE_2012

PLACES = Path(__file__).resolve().parents[1] / "tests" / "known" / "openings.json"
FIRST = 900_000  # the numbers below belong to towns and to lights far from them
AWAY = 1  # years between the light and the opening
ENOUGH = 0.8  # of the openings that are no example. Quiet places and old towns must all be right


def follow(places: list[dict], grey: np.ndarray, window: Window = INDIA) -> list[dict]:
    """A light for every place: the brightest box within three km of it."""
    nobody, lights = Around([]), []
    for number, place in enumerate(places):
        x, y, bright = find(grey, place["lat"], place["lon"], nobody, window)
        about = {key: place[key] for key in ("name", "kind", "opened")} | {"example": "example" in place}
        lights.append({"id": FIRST + number, "x": x, "y": y, "light": round(bright, 2), **about})
    return lights


def compare(lights: list[dict], years: dict) -> tuple[list[dict], bool]:
    """What the history says about every place, and whether it says enough of them right."""
    said, rows = {one["id"]: one for one in years["lights"]}, []
    for light in lights:
        if light["id"] not in said:
            raise LookupError(f"the history does not have {light['name']}: run it again with known.json")
        since, opened = said[light["id"]]["since"], light["opened"]
        if opened in (None, BEFORE_2012):
            right = since == opened
        else:
            right = isinstance(since, int) and abs(since - int(opened[:4])) <= AWAY
        rows.append(light | {"since": since, "slowly": said[light["id"]]["slowly"], "right": right})
    judges = [row for row in rows if not row["example"]]
    openings = [row["right"] for row in judges if row["opened"] not in (None, BEFORE_2012)]
    others = [row["right"] for row in judges if row["opened"] in (None, BEFORE_2012)]
    return rows, sum(openings) >= math.ceil(ENOUGH * len(openings)) and all(others)


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pipeline.known", description=__doc__.split("\n")[0])
    parser.add_argument("step", nargs="?", choices=["follow", "check"], default="follow")
    file = work() / "known.json"
    if parser.parse_args(arguments).step == "follow":
        grey = np.asarray(Image.open(work() / "eras" / "late.png"))
        lights = follow(json.loads(PLACES.read_text(encoding="utf-8"))["places"], grey)
        write(file, {"made": date.today().isoformat(), "credit": CREDIT, "lights": lights})
        print(f"{len(lights)} places with a known year in {file}")
        return 0
    years = json.loads((work() / "history" / "years.json").read_text())
    rows, passed = compare(json.loads(file.read_text())["lights"], years)
    for row in rows:
        verdict = "right" if row["right"] else "WRONG"
        remarks = ", slowly" * row["slowly"] + " (only an example)" * row["example"]
        print(f"{verdict}  {row['name']}: opened {row['opened']}, lit since {row['since']}{remarks}")
    print("passed" if passed else "failed")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
