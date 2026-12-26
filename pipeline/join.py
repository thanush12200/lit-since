"""One entry for every town, from three sources that do not agree.

GeoNames knows how many people live in a town and has its older spellings, but some of its positions are
far away. The map has the best positions, but it calls some colonies towns and some towns villages.
Wikidata says for many towns which entry of the one belongs to which entry of the other.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from math import inf

from .near import Around, distance
from .osm import sensitive_name
from .spelling import LANGUAGES, alike, plain, sound

LEAST = 5000  # people. Smaller places of GeoNames are mostly villages, and their number is often missing
ENOUGH = 4  # the cost up to which two entries are one place, see _cost
ALIKE = 0.85
DOUBLE = 3  # km between two entries of one town
TWIN = 5  # km between two entries with the very same name
NEAR = 10  # km between two entries of a large city
FAR = 25  # km between a town and its position at GeoNames, when Wikidata says that they belong together
LARGE = 100_000  # people: a city that can have quarters
CROWD = 50_000  # people: with so many a village would be a town. The map gives some the people of their district

# What is sometimes marked as a town on the map
BUILDINGS = re.compile(
    r"\b(garden|house|colony|road|township|area|jetty|society|sector|phase|layout|chowk|school|farm)\b", re.I
)


@dataclass
class Place:
    """A town, with everything the sources say about its names."""

    id: int  # at GeoNames, or minus the number of its point on the map, or see _census_towns
    lat: float
    lon: float
    people: int
    state: str
    kind: str  # as OpenStreetMap calls it. Empty: it is not on the map
    names: dict[str, str]  # by source: g GeoNames, o OpenStreetMap, e its English name there, w Wikidata
    strange: bool  # whether GeoNames has never heard of the name on the map
    old: set[str]  # names that the map calls old
    other: list[str]  # more spellings
    local: dict[str, str]  # names in Kannada and Hindi from the map
    numbers: set[str]  # at GeoNames and Wikidata
    doubtful: bool = False  # nothing but the word "town" on the map speaks for it

    def is_no_town(self, name: str) -> bool:
        return sensitive_name({"name": name}) or (self.doubtful and bool(BUILDINGS.search(name)))


def numbered(items: dict[str, dict]) -> dict[str, dict[str, dict]]:
    """The items of Wikidata by their own number and by their number at GeoNames, which can have several."""
    found = {number: {number: item} for number, item in items.items()}
    for number, item in items.items():
        for other in item["geonames"]:
            found.setdefault(other, {})[number] = item
    return found


def join(geonames: list[dict], osm: list[dict], items: dict[str, dict], towns: Sequence[dict] = ()) -> list[Place]:
    """The towns of GeoNames and of the map, each of them once. `towns` are those of Wikidata."""
    osm = _with_towns([other for other in osm if _latin(other)], towns)
    on_map = Around(osm, lambda other: (other["lat"], other["lon"]))
    known, tagged = numbered(items), defaultdict(list)
    for other in osm:
        tagged[other.get("wikidata")].append(other)

    partners, alone = defaultdict(list), []
    for place in geonames:
        if place["people"] >= LEAST:
            same = known.get(str(place["id"]), {})
            place = place | {"other": [*place["other"], *(item["english"] for item in same.values() if "english" in item)]}
            candidates = _candidates(place, on_map, same, tagged)
            if best := min(candidates, default=None, key=lambda found: found[:2]):
                partners[best[1]].append((best[0], place["id"], place))
            else:
                alone.append(place)

    moved = _misplaced(alone, osm, partners, on_map)
    for place, other in moved:
        partners[other["osm"]].append((ENOUGH, place["id"], place))
    gone = {place["id"] for place, _ in moved}

    small = _without_people(geonames, [other for other in osm if other["osm"] not in partners and _is_listed(other)])
    places = []
    for other in osm:
        if entries := partners.get(other["osm"]):
            places.append(_merge([place for *_, place in sorted(entries, key=lambda entry: entry[:2])], other))
        elif _is_listed(other):
            places.append(_merge(small[other["osm"]], other))
            places[-1].doubtful = not (small[other["osm"]] or other.keys() & {"people", "wikidata", "seat"})
    for place in alone:
        if place["id"] not in gone:
            places.append(_merge([place], None))
            places[-1].state = _state(place["lat"], place["lon"], on_map)
    places += _census_towns(towns, places, on_map)
    places = _without_quarters(_without_doubles(places), known)
    return [place for place in places if not any(map(place.is_no_town, place.names.values()))]


def _with_towns(osm: list[dict], towns: Iterable[dict]) -> list[dict]:
    """Marks what Wikidata calls a town. Many of these are only villages on the map."""
    on_map, found = Around(osm, lambda other: (other["lat"], other["lon"])), {}
    for town in towns:
        near = on_map(town["lat"], town["lon"], DOUBLE)
        same = [other for _, other in near if any(alike(town["name"], name) >= ALIKE for name in _latin(other))]
        if same:
            found[min(same, key=_rank)["osm"]] = {"town": True, "wikidata": town["wikidata"]}
    return [found.get(other["osm"], {}) | other for other in osm]


def _census_towns(towns: Sequence[dict], places: list[Place], on_map: Around) -> list[Place]:
    """Census towns that only Wikidata knows, most of them in West Bengal. 92 in 100 positions are right to 3 km.

    Their id is minus the number at Wikidata, moved away from all the numbers of points on the map.
    """
    near, found = Around(places), []
    for town in towns:
        name, lat, lon = _shown(town["name"]), town["lat"], town["lon"]
        known = [other for _, place in near(lat, lon, NEAR) for other in (*place.names.values(), *place.other)]
        if town["census"] and name and not any(alike(name, other) >= ALIKE for other in known):
            number, state = -(10**12 + int(town["wikidata"][1:])), _state(lat, lon, on_map)
            found.append(Place(number, lat, lon, 0, state, "", {"w": name}, False, set(), [], {}, {town["wikidata"]}))
    return found


def _is_listed(other: dict) -> bool:
    """Whether a place on the map is worth a line of its own: a town, or a village that people know."""
    known = "wikidata" in other and any(language in other for language in LANGUAGES)
    return _rank(other) == 0 or "town" in other or other.get("people", 0) >= LEAST or known


def _misplaced(alone: list[dict], osm: list[dict], partners: dict, on_map: Around) -> list[tuple[dict, dict]]:
    """Places far from the town that they mean: it has the same name, state and size, and is the only one."""
    towns = defaultdict(list)
    for other in osm:
        if _rank(other) == 0:
            people = max([entry[-1]["people"] for entry in partners.get(other["osm"], ())] + [other.get("people", 0)])
            towns[sound(_latin(other)[0]), other["state"]].append((people, other))
    found = []
    for place in alone:
        same = towns[sound(place["name"]), _state(place["lat"], place["lon"], on_map)]
        if len(same) != 1 or not 0.7 < place["people"] / (same[0][0] or inf) < 1.4:
            continue
        # A town that already has its entry at GeoNames can have a namesake, but no large one that the map misses
        if same[0][1]["osm"] not in partners or place["people"] >= LARGE / 2:
            found.append((place, same[0][1]))
    return found


def _state(lat: float, lon: float, on_map: Around) -> str:
    """The state of most of the five nearest places. GeoNames has some fifty towns in the wrong state."""
    votes = Counter(other["state"] for _, other in on_map(lat, lon, FAR)[:5])
    return votes.most_common(1)[0][0] if votes else ""


def _candidates(place: dict, on_map: Around, items: dict[str, dict], tagged: dict) -> Iterable[tuple]:
    """What this place of GeoNames can be on the map, with the cost of saying so."""
    spots = [place, *(item for item in items.values() if "lat" in item)]
    for spot in spots:
        for km, other in on_map(spot["lat"], spot["lon"], 2 * ENOUGH):
            if (cost := _cost(place, other, km)) <= ENOUGH:
                yield cost, other["osm"], other
    for number in items:
        for other in tagged.get(number, ()):  # wrong positions at GeoNames are up to 16 km away
            km = distance(place, other)
            if km <= FAR and _likeness(place, other) >= ALIKE:
                yield km / FAR, other["osm"], other


def _cost(place: dict, other: dict, km: float) -> float:
    """How badly something on the map fits a place of GeoNames. 0 is perfect.

    A name that is only alike counts as much as two more km, and so does a village instead of a town.
    """
    cost = km / 2 + _rank(other)
    if cost > ENOUGH:
        return inf
    likeness = _likeness(place, other)
    if likeness == 1:
        return cost
    if likeness >= ALIKE:
        return cost + 1
    longer = km <= DOUBLE and any(_one_inside_the_other(place["name"], name) for name in _latin(other))
    if _rank(other) == 0 and (longer or (km <= 1 and likeness >= 0.65)):
        return cost + 2
    return inf


def _rank(other: dict) -> int:
    """0 for towns and seats of districts, 1 for villages, 2 for quarters."""
    return 0 if other["kind"] in ("city", "town") or other.get("seat") else 1 if other["kind"] == "village" else 2


def _likeness(place: dict, other: dict) -> float:
    """1 for the same name, a little less for an older spelling that fits."""
    names = _latin(other)
    likeness = max((alike(place["name"], name) for name in names), default=0)
    if likeness == 1:
        return 1
    old = {sound(name) for name in place["other"]}
    if any(sound(name) in old for name in names):
        return max(likeness, 0.99)
    if _rank(other) == 0 and any(alike(one, name) >= 0.9 for one in old for name in names):
        return max(likeness, 0.9)
    return likeness


def _one_inside_the_other(one: str, other: str) -> bool:
    """Mahnar and Mahnar Bazar."""
    one, other = set(one.lower().split()), set(other.lower().split())
    return one <= other or other <= one


def _latin(other: dict) -> list[str]:
    """Its names in Latin letters, the main one first."""
    names = [other["name"], other.get("english"), *other.get("other", ())]
    return [name for name in map(_shown, names) if name]


def _shown(name: str | None) -> str:
    """The name in Latin letters without a remark, as it can be shown. Empty: it is in another script."""
    name = plain(re.sub(r"\s*[(,/].*", "", name or ""))
    if not re.search("[A-Za-z]{2}", name):
        return ""
    return name if name[0].isupper() and not name.isupper() else name.title()


def _without_people(geonames: list[dict], towns: list[dict]) -> dict[str, list[dict]]:
    """What GeoNames has for towns of the map that it does not know to be towns."""
    near = Around((place for place in geonames if place["people"] < LEAST), lambda place: (place["lat"], place["lon"]))
    fits = [
        (-_likeness(place, town), km, town["osm"], place)
        for town in towns
        for km, place in near(town["lat"], town["lon"], DOUBLE)
    ]
    found, given = {town["osm"]: [] for town in towns}, set()
    for likeness, _, town, place in sorted(fits, key=lambda fit: fit[:3]):
        if -likeness >= ALIKE and not found[town] and place["id"] not in given:
            found[town] = [place]
            given.add(place["id"])
    return found


def _merge(entries: list[dict], other: dict | None) -> Place:
    """One place from its entries at GeoNames, the best one first, and from what the map says."""
    names, spellings = {}, [name for entry in entries for name in (entry["name"], *entry["other"])]
    if entries:
        names["g"] = entries[0]["name"]
    on_map = _latin(other) if other else []
    if on_map:
        names["o"] = on_map[0]
    where, other = other or entries[0], other or {}
    crowd = other.get("people", 0) >= CROWD and other["kind"] not in ("city", "town")
    if english := _shown(other.get("english")):
        names["e"] = english
    numbers = [str(entry["id"]) for entry in entries] + [other[key] for key in ("wikidata",) if key in other]
    return Place(
        id=entries[0]["id"] if entries else -int(other["osm"][1:]),
        lat=where["lat"],
        lon=where["lon"],
        people=(entries and entries[0]["people"]) or (0 if crowd else other.get("people", 0)),
        state=other.get("state", ""),
        kind=other.get("kind", ""),
        names=names,
        strange=bool(on_map and spellings) and max(alike(on_map[0], name) for name in spellings) < 0.6,
        old={_shown(name) for name in other.get("old", ())} - set(on_map[:1]),
        other=list(dict.fromkeys(name for name in spellings + on_map if name not in names.values())),
        local={language: other[language] for language in LANGUAGES if language in other},
        numbers=set(numbers),
    )


def _without_doubles(places: list[Place]) -> list[Place]:
    """The same town can be on the map twice, or at GeoNames under two spellings."""
    order = sorted(places, key=lambda place: (place.people, place.kind == "city", place.kind == "town"), reverse=True)
    near, position, gone = Around(places), {id(place): n for n, place in enumerate(order)}, set()
    for place in order:
        if id(place) in gone:
            continue
        for km, other in near(place.lat, place.lon, NEAR):
            if position[id(other)] > position[id(place)] and id(other) not in gone and _same(place, other, km):
                gone.add(id(other))
                _absorb(place, other)
    return [place for place in places if id(place) not in gone]


def _same(one: Place, other: Place, km: float) -> bool:
    pairs = [(a, b) for a in one.names.values() for b in other.names.values()]
    if km > DOUBLE and not other.doubtful:  # a large city has no neighbour of the same name at all
        return (one.people >= LARGE or km <= TWIN) and any(sound(a) == sound(b) for a, b in pairs)
    if other.doubtful and any(_one_inside_the_other(a, b) for a, b in pairs):
        return True
    return bool(one.numbers & other.numbers) or any(alike(a, b) >= ALIKE for a, b in pairs)


def _absorb(place: Place, other: Place) -> None:
    if other.kind and not place.kind:
        place.kind, place.lat, place.lon, place.state = other.kind, other.lat, other.lon, other.state
    if place.id < 0 < other.id:
        place.id, place.people = other.id, other.people or place.people
    names = [*place.other, *other.names.values(), *other.other]
    place.names = other.names | place.names
    place.other = list(dict.fromkeys(name for name in names if name not in place.names.values()))
    place.local = other.local | place.local
    place.numbers |= other.numbers
    place.old |= other.old


def _without_quarters(places: list[Place], known: dict) -> list[Place]:
    """A quarter shares the light of its city. What the map calls a town is none, unless that is doubtful."""
    cities = Around(place for place in places if place.kind in ("city", "town") and place.people >= LARGE)

    def city_of(place: Place) -> Place | None:
        # Many quarters are only at GeoNames, which calls them towns. A real town is known elsewhere too
        town = place.kind == "village" or (not place.kind and (place.id < 0 or place.numbers & known.keys()))
        for km, city in cities(place.lat, place.lon, FAR):
            if km <= _radius(city) * (1 if town else 1.5) and (not town or city.people >= 5 * place.people):
                return city
        return None

    kept = []
    for place in places:
        city = None if place.kind in ("city", "town") and not place.doubtful else city_of(place)
        if not city:
            kept.append(place)
            continue
        parts = {part for name in city.names.values() for part in name.lower().split("-")}  # Vasai-Virar
        city.other += [name for name in place.names.values() if name.lower() in parts]
    return kept


def _radius(city: Place) -> float:
    """About how far a city reaches, in km: 2 with 100,000 people, 6 with a million, 16 with twelve."""
    return 2.2 * (city.people / LARGE) ** 0.4
