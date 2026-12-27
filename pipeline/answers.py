"""What came on here? New lights with a name, for the question of the day.

    python -m pipeline.answers                  writes new-lights.json with its rivers and daytime pictures
    python -m pipeline.answers check            says which answers are not proven, and writes nothing
    python -m pipeline.answers check --pages    looks for every quote on its page too

The answers are in answers/lights.json, the rules for them in pipeline.proof. What is not proven is left
out and reported, and the exit code is 1.
"""

import argparse
import json
import re
import sys
from collections import Counter
from collections.abc import Iterator
from datetime import date
from hashlib import sha256
from math import cos, radians
from pathlib import Path

from .daylight import credit, publish
from .near import KM, distance
from .osm import write
from .paths import site, work
from .pictures import NoAnswer
from .proof import ANSWERS, KINDS, named
from .quotes import check
from .spots import FIRST_FAR

BESIDE = 5  # km around a light in which nothing on the map may be a wrong answer
NEARBY = 10  # km. So near, what stands at another light counts as well

# Large works often have these beside them, also where the map does not know it
SERVANTS = {"industrial area", "power station", "railway", "substation"}
WORKS = {"cement works", "factory", "mine", "oil and gas", "port", "refinery", "steel works"}
TOGETHER = (
    {"cement works", "mine"},
    {"dam", "power station"},
    {"oil and gas", "port", "refinery"},
    {"solar park", "substation", "wind park"},
)
EVERYWHERE = {"town", "village"}  # beside every light, so never a wrong answer
BOUND = {"port": {"coast", "river"}, "dam": {"forest", "hill", "river"}}  # nobody would believe them elsewhere

NOTHING = Counter()

FACTS = ("id", "lat", "lon", "light", "before", "state", "town", "km", "since", "slowly", "came", "land", "name")


def questions(lights: list[dict], sites: list[dict]) -> Iterator[tuple[dict, tuple[list[str], int] | None]]:
    """Every light with its question. The answers take turns: people come back, and they would soon know the one
    that is offered all the time and never right."""
    seen = Counter()
    for light in lights:
        asked = question(light, [other for other in lights if other is not light], _beside(light, sites), seen)
        if asked:
            seen.update(asked[0])
        yield light, asked


def question(light: dict, others: list[dict], beside: set[str], seen: Counter = NOTHING) -> tuple[list[str], int] | None:
    """Four answers and the position of the right one. Nothing when there are too few others.

    The wrong ones are the right ones of other lights: of other kinds, and never true here as well.
    `beside` are the kinds of all things that the map has around the light, and `seen` says how often each
    answer was in a question before this one.
    """
    nearby = {other["kind"] for other in others if distance(light, other) < NEARBY}
    rivals = [other for other in others if not _may_be_true(light["kind"], other["kind"], beside, nearby)]
    rivals.sort(key=lambda other: (_strange(light, other), seen[other["answer"]], _chance(light, other["answer"])))
    wrong, said = {}, {light["answer"].casefold()}
    for other in rivals:
        words = other["answer"].casefold()  # a factory and steel works can both be "A steel plant"
        if other["kind"] not in wrong and words not in said:
            wrong[other["kind"]] = other["answer"]
            said.add(words)
    four = [light["answer"], *list(wrong.values())[:3]]
    if len(four) < 4:
        return None
    four.sort(key=lambda answer: _chance(light, f"place of {answer}"))
    return four, four.index(light["answer"])


def _may_be_true(kind: str, other: str, beside: set[str], nearby: set[str]) -> bool:
    both = {kind, other}
    return (
        kind == other
        or other in EVERYWHERE | nearby
        or not beside.isdisjoint(KINDS[other])
        or (both <= SERVANTS | WORKS and not both <= WORKS)
        or any(both <= group for group in TOGETHER)
    )


def _strange(light: dict, other: dict) -> int:
    """How odd an answer would sound here. The best ones are from the same kind of land."""
    odd = light["land"] not in BOUND.get(other["kind"], {light["land"]})
    return 2 * odd + (light["land"] != other["land"])


def _chance(light: dict, words: str) -> bytes:
    """A number that looks like chance, but is the same every time."""
    return sha256(f"{light['id']} {words}".encode()).digest()


def _beside(light: dict, sites: list[dict]) -> set[str]:
    """The kinds of everything whose edge the map has within a few km."""
    up = BESIDE / KM
    side = up / cos(radians(light["lat"]))
    found = set()
    for thing in sites:
        west, south, east, north = thing["box"]
        if west - side <= light["lon"] <= east + side and south - up <= light["lat"] <= north + up:
            found.add(thing["kind"])
    return found


def build(file: Path = ANSWERS) -> tuple[int, dict[str, list[str]]]:
    """Write new-lights.json and everything that belongs to it. How many lights it has, and what is wrong with the others."""
    good, wrong = named(file)
    ready = []
    for light in good:
        try:
            _copy_river(light["id"])
            day = publish(light)
            if "after" not in day:
                raise LookupError("there is no clear daytime picture that may be shown")
        except (LookupError, NoAnswer) as problem:
            wrong[f"{light['id']} {light['name']}"] = [str(problem)]
        else:
            ready.append(light | {"day": day})

    sites = json.loads((work() / "osm" / "sites.json").read_text())["sites"]
    shown = []
    for light, asked in questions(ready, sites):
        if asked:
            shown.append(_entry(light, *asked))
        else:
            wrong[f"{light['id']} {light['name']}"] = ["there are not three wrong answers for it"]
    about = {"made": date.today().isoformat(), "credit": credit([light["day"] for light in shown])}
    write(site() / "new-lights.json", about | {"lights": shown})
    _clear({light["id"] for light in shown})
    return len(shown), wrong


def _entry(light: dict, choices: list[str], answer: int) -> dict:
    sources = [{key: one.get(key) or "" for key in ("publisher", "date", "url", "quote")} for one in light["sources"]]
    told = {key: light[key] for key in FACTS} | {"choices": choices, "answer": answer}
    return told | {key: light[key] for key in ("about", "map")} | {"sources": sources, "day": light["day"]}


def _copy_river(number: int) -> None:
    old, new = work() / "river", site() / "river"
    files = [f"{number}.webp", f"{number}.json"]
    if not all((old / name).exists() for name in files):
        raise LookupError("it has no river")
    new.mkdir(parents=True, exist_ok=True)
    for name in files:
        part = new / f"{name}.part"
        part.write_bytes((old / name).read_bytes())
        part.replace(new / name)


def _clear(shown: set[int]) -> None:
    """A light that lost its name leaves the website with everything that shows where it is."""
    for file in [*(site() / "river").glob("*"), *(site() / "daylight").glob("*")]:
        number = re.match(r"\d+", file.name)
        if number and int(number[0]) >= FIRST_FAR and int(number[0]) not in shown:
            file.unlink()


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pipeline.answers", description=__doc__.split("\n")[0])
    parser.add_argument("step", nargs="?", choices=["build", "check"], default="build")
    parser.add_argument("--pages", action="store_true", help="with check: open the sources and look for every quote")
    parser.add_argument("--answers", type=Path, default=ANSWERS, metavar="FILE", help="another list, to try something")
    asked = parser.parse_args(arguments)
    if asked.step == "check":
        good, wrong = named(asked.answers)
        if asked.pages:
            wrong |= check(good)
            good = [one for one in good if f"{one['id']} {one['name']}" not in wrong]
        said = f"{len(good)} of {len(good) + len(wrong)} answers are proven"
    else:
        number, wrong = build(asked.answers)
        said = f"{number} new lights with a name, {len(wrong)} left out"
    for light, problems in wrong.items():
        for problem in problems:
            print(f"{light}: {problem}")
    print(said)
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
