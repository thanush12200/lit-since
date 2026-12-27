"""Two programs without any model. An agent that does not beat them is not worth its price.

`nearest` takes the nearest works of the map. `careful` is the best that we could write in a few lines:
it also knows the open lists, how often things of a kind shine, when they opened, and that a highway can shine too.
"""

import re
from collections.abc import Iterator

from pipeline.proof import KINDS

from .atlas import Atlas
from .checks import dated, problems
from .tools import FAR, Record, applications, big_roads, record_of

ROADS = ("expressway", "national highway", "state highway")
# What a record calls a thing, and what an answer calls it
ANSWER = {seen: kind for kind, all_seen in KINDS.items() for seen in all_seen}
ANSWER |= dict.fromkeys(ROADS, "road") | {"application": "factory"}
WORKS = ("mine", "factory", "steel works", "cement works", "refinery", "oil and gas", "industrial area")
WORKS += ("power station", "solar park", "wind park", "airport")
# How many of a kind have light of their own, measured in docs/measurements.md
SHINES = {"refinery": 1, "factory": 0.79, "oil and gas": 0.78, "industrial area": 0.65, "steel works": 0.64, "harbour": 0.63}
SHINES |= {"railway yard": 0.62, "cement works": 0.56, "university": 0.55, "stadium": 0.54, "toll plaza": 0.46}
SHINES |= {"power station": 0.43, "airport": 0.39, "place of worship": 0.35, "substation": 0.32, "mine": 0.29}
SHINES |= {"quarry": 0.16, "solar park": 0.16, "dam": 0.04, "wind park": 0.01}
FITS = 5  # so much more likely is something that opened when the light came
GATE = 0.5  # km from a light to the road that it can come from
COMPANY = re.compile(r"\b(ltd|limited|pvt|private|llp|inc)\b", re.IGNORECASE)  # an authority does not shine


def nearest(atlas: Atlas, light: dict) -> dict | None:
    """The nearest factory, mine, power station or airport of the map that has a name."""
    for one in atlas.things(light["lat"], light["lon"], FAR):
        if one["source"] == "OpenStreetMap" and one["name"] and ANSWER.get(one["kind"]) in WORKS:
            return _answer(record_of(one))
    return None


def careful(atlas: Atlas, light: dict) -> dict | None:
    """The first guess that has a name and passes the checks."""
    for proof in _guesses(atlas, light):
        if proof["name"] and proof["kind"] in ANSWER:
            answer = _answer(proof)
            if not problems(answer | {"record": 1}, [proof], light):
                return answer
    return None


def _guesses(atlas: Atlas, light: dict) -> Iterator[Record]:
    """The best guess first: the place where a road is lit, the works that most likely shine, a builder, a road."""

    def chance(one: dict) -> float:
        fits = FITS if one["since"] and dated(light) else 1  # one whose year does not fit fails the checks
        return fits * SHINES.get(one["kind"], 0) / (1 + one["km"])

    lat, lon = light["lat"], light["lon"]
    things = atlas.things(lat, lon, FAR)
    beside = big_roads(atlas, lat, lon, GATE)
    roads = [one for one in beside if one["kind"] in ROADS]
    plazas = [record_of(one) for one in things if one["kind"] == "toll plaza" and one["km"] <= GATE]
    yield from plazas
    if plazas or len(roads) < len(beside):  # what is not a road is an exit
        yield from roads
    yield from map(record_of, sorted(things, key=lambda one: (-chance(one), -one["hectares"])))
    yield from (one for one in applications(atlas, lat, lon) if COMPANY.search(one["name"]))
    yield from roads


def _answer(proof: Record) -> dict:
    return {"name": proof["name"], "kind": ANSWER[proof["kind"]], "proof": proof}
