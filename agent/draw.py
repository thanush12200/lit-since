"""Draws the places of the test, once and by chance.

python -m agent.draw    writes agent/places.json. The accepted names are added by hand, before anybody answers
"""

import json
import random
import sys
from collections.abc import Iterable

from pipeline.proof import named

from .round import GIVEN, PLACES

TUNING, LOCKED = 20, 40
SEED = 1
SAME = ()  # numbers of lights that have the same name, as several junctions of one expressway do


def draw(lights: list[dict], same: Iterable[tuple[int, ...]] = SAME) -> list[dict]:
    """The first of these are to learn from. Of several lights of the same thing only one can be drawn."""
    mixed = sorted(lights, key=lambda one: one["id"])
    random.Random(SEED).shuffle(mixed)
    group = {number: numbers for numbers in same for number in numbers}
    chosen: dict[object, dict] = {}
    for light in mixed:
        chosen.setdefault(group.get(light["id"], light["id"]), light)
    if len(chosen) < TUNING + LOCKED:
        raise ValueError(f"{len(chosen)} are not enough")
    parts = ["tuning"] * TUNING + ["locked"] * LOCKED
    return [
        {key: light[key] for key in GIVEN} | {"part": part, "accepted": []}
        for part, light in zip(parts, chosen.values(), strict=False)
    ]


def main() -> None:
    if PLACES.exists():
        sys.exit(f"The places are drawn once. {PLACES} is there already")
    lights, _ = named()
    places = ",\n  ".join(json.dumps(one) for one in draw(lights))
    PLACES.write_text(f'{{"places": [\n  {places}\n]}}\n')
    print(f"{TUNING + LOCKED} of {len(lights)} lights are in {PLACES}. Now write down the accepted names")


if __name__ == "__main__":
    main()
