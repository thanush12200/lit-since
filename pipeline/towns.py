"""Every Indian town that people may type, with its names and its light.

`python -m pipeline.towns` joins three sources and writes work/towns.json and two files for the site:

- GeoNames (CC BY 4.0): places with 5,000 or more people, and older spellings of their names,
- OpenStreetMap (ODbL 1.0), read by pipeline.osm: towns that GeoNames misses, positions and names,
- Wikidata (CC0): names in Kannada and Hindi, and census towns that the other two miss.
"""

import json
import re
from bisect import bisect_right
from collections import Counter
from datetime import date
from hashlib import sha256

import numpy as np
from PIL import Image

from . import geonames, spots
from .join import DOUBLE, LEAST, NEAR, Place, join, numbered
from .near import Around, distance
from .osm import closed, on_closed_land, sensitive_name, write
from .paths import site, work
from .spelling import LANGUAGES, alike, has_remark, in_script, plain, same_sound
from .wikidata import look_up
from .wikidata import towns as towns_of_wikidata

# People and nW/cm2/sr. Of the towns with 100,000 people whose position is sure, 99 in 100 are brighter than 5
FAINT = ((1_000_000, 15), (100_000, 4))
# People. The search needs no more than this: who types a letter looks for a large town first
SIZES = (5_000, 10_000, 20_000, 50_000, 100_000, 200_000, 500_000, 1_000_000, 3_000_000)
CREDIT = {
    "credit": "© OpenStreetMap contributors (ODbL 1.0), GeoNames (CC BY 4.0), Wikidata (CC0)",
    "licence": "ODbL 1.0, https://opendatacommons.org/licenses/odbl/1-0/",
}

# Words of nicknames (City of Lakes) and of areas that are named after a town
NO_NAME = re.compile(
    r"\b(of|the|district|division|taluk[as]?|taluq|tehsil|tahsil|mandal|block|panchayat|municipality|corporation)\b", re.I
)


def named(place: Place, known: dict[str, dict[str, dict]]) -> dict:
    """The place with one name for each language, all other spellings, and where the names come from.

    `known` comes from `numbered`.
    """
    item = _item(place, known)
    names = place.names | ({"w": name} if (name := _clean(item.get("english", ""))) else {})
    votes = Counter(name.lower() for name in names.values())
    for name in place.old:
        votes[name.lower()] = 0
    if place.strange and votes[names["o"].lower()] == 1:
        votes[names["o"].lower()] = 0
    best = max(names, key=lambda source: (votes[names[source].lower()], "gweo".index(source)))
    spellings = [*names.values(), *place.other, *item.get("other", ())]
    record, source = {"id": place.id, "name": names[best]}, best.replace("e", "o")
    for language in LANGUAGES:
        record[language] = ""
        for origin, name in (("w", item.get(language)), ("o", place.local.get(language))):
            name = in_script(name, language)
            if record[language] or not name or not same_sound(name, spellings):
                continue
            if has_remark(name, record["name"], spellings):
                continue
            record[language] = name
            source += origin
        source += "" if record[language] else "-"
    seen = {_letters(record["name"])}
    record["other"] = []
    for name in map(_clean, spellings):
        if name and _letters(name) not in seen:
            seen.add(_letters(name))
            record["other"].append(name)
    return record | {
        "kind": place.kind,
        "state": place.state,
        "lat": round(place.lat, 4),
        "lon": round(place.lon, 4),
        "people": place.people,
        "from": source + ("o" if place.kind else "g" if place.id > 0 else "w"),
    }


def _item(place: Place, known: dict[str, dict[str, dict]]) -> dict:
    """What Wikidata has about this place. Some numbers on the map and at Wikidata belong to a namesake."""
    candidates, fitting = {}, []
    for number in place.numbers:
        candidates |= known.get(number, {})
    for number, item in candidates.items():
        km = distance(vars(place), item) if "lat" in item else DOUBLE
        spellings = [*place.names.values(), *place.other]
        likeness = max((alike(item["english"], name) for name in spellings), default=0) if "english" in item else 1
        if km <= NEAR and (likeness >= 0.6 or km < DOUBLE):
            fitting.append((-sum(language in item for language in LANGUAGES), km, number, item))
    return min(fitting, default=({},), key=lambda found: found[:3])[-1]


def _clean(name: str) -> str:
    """A spelling that people may type. Codes, nicknames, remarks and the name of the barracks are none."""
    name = plain(name or "")
    if not re.fullmatch(r"[A-Za-z][A-Za-z .'-]{2,}", name) or (name.isupper() and len(name) <= 4):
        return ""
    return "" if NO_NAME.search(name) or sensitive_name({"name": name}) else name


def _letters(name: str) -> str:
    return re.sub("[^a-z]", "", name.lower())


# --- files ---


def believable(places: list[dict], grey: np.ndarray) -> list[dict]:
    """Without the numbers of people that the light contradicts.

    Some villages on the map carry the people of their whole district. Where only GeoNames has the
    place, its position is wrong: such a place is left out.
    """
    kept, nobody = [], Around([])
    for place in places:
        least = next((light for people, light in FAINT if place["people"] >= people), 0)
        if least and spots.find(grey, place["lat"], place["lon"], nobody)[-1] < least:
            if place["from"][-1] == "g":
                continue
            place = place | {"people": 0}
        kept.append(place)
    return kept


def for_site(places: list[dict], lights: list[dict]) -> tuple[dict, dict]:
    """What the search needs: every light with the names of its places, and all their other spellings.

    A light stands at the position of its number, None is a number that is no longer used. All lists about
    places have the order of the names in `lights`. Both files carry the same `match`: a browser may
    still have an older copy of one of them.
    """
    known = {place["id"]: place for place in places}
    rows = [None] * (1 + max(light["id"] for light in lights))
    for light in lights:
        names = [known[one]["name"] for one in light["places"]]
        rows[light["id"]] = [round(light["lat"], 3), round(light["lon"], 3), light["light"], *names]
    order = [known[one] for light in sorted(lights, key=lambda light: light["id"]) for one in light["places"]]
    states = sorted({place["state"] for place in places})
    match = {"match": sha256(json.dumps([place["id"] for place in order]).encode()).hexdigest()[:8]}
    first = {
        "states": states,
        "lights": rows,
        "state": [states.index(place["state"]) for place in order],
        "size": "".join(str(bisect_right(SIZES, place["people"])) for place in order),
        "from": "".join(place["from"][0] for place in order),
    }
    second = {field: [place[field] for place in order] for field in (*LANGUAGES, "other")}
    second["from"] = {
        language: "".join(place["from"][n] for place in order) for n, language in enumerate(LANGUAGES, start=1)
    }
    return match | first, match | second


def main() -> None:
    towns = geonames.places(work() / "geonames")
    on_map = json.loads((work() / "osm" / "places.json").read_text())["places"]
    items = look_up([str(town["id"]) for town in towns if town["people"] >= LEAST], work() / "wikidata")
    joined = join(towns, on_map, items, towns_of_wikidata(work() / "wikidata"))
    known = numbered(look_up([one for place in joined for one in place.numbers], work() / "wikidata"))

    eras = json.loads((work() / "eras" / "eras.json").read_text())
    grey = np.asarray(Image.open(work() / "eras" / "late.png"))
    places = believable([named(place, known) for place in joined], grey)
    file = work() / "towns.json"
    last = json.loads(file.read_text()) if file.exists() else {}
    if last.get("provisional"):  # its numbers were never published
        last = {}
    lights, free = spots.number(places, grey, last, shut=on_closed_land)
    early = np.asarray(Image.open(work() / "eras" / "early.png"))
    for light in lights:
        light["before"] = round(eras["steady"]["factor"] * spots.box(early, light["x"], light["y"]), 2)
        light["yearly"] = closed(light["lat"], light["lon"], sites=False) is not None

    nights = eras["late"]
    made = {"made": date.today().isoformat(), "late": {"first": nights[0], "last": nights[-1], "nights": len(nights)}}
    if eras.get("provisional"):
        made["provisional"] = True
    write(file, made | CREDIT | {"next_light": free, "lights": lights, "places": places})
    first, second = for_site(places, lights)
    write(site() / "places.json", made | CREDIT | first)
    write(site() / "spellings.json", made | CREDIT | second)
    _report(places, lights, last)


def _report(places: list[dict], lights: list[dict], last: dict) -> None:
    old = {light["id"] for light in last.get("lights", ())}
    kept = sum(light["id"] in old for light in lights)
    print(f"{len(places)} places, {len(lights)} lights: {kept} kept their number, {len(old) - kept} are gone")
    bright = {light["id"]: light["light"] for light in lights}
    for title, chosen in (
        ("all", places),
        ("Karnataka", [place for place in places if place["state"] == "Karnataka"]),
        ("over 20,000 people", [place for place in places if place["people"] > 20_000]),
    ):
        named = ", ".join(f"{sum(bool(place[language]) for place in chosen)} {language}" for language in LANGUAGES)
        dark = sum(bright[place["light"]] < spots.FOLLOWED for place in chosen)
        print(f"{title}: {len(chosen)} places, {named}, {dark} too dark to follow")


if __name__ == "__main__":
    main()
