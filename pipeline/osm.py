"""What stands in India, from OpenStreetMap.

`python -m pipeline.osm` reads the extract of India (1.7 GB, downloaded once) and writes four small
files into work/osm:

- places.json: cities, towns, villages and quarters with their names,
- sites.json: what can shine at night, from steel works to toll plazas,
- states.json: the outlines of the states, only to tell in which one a place is,
- closed.json: the areas that are never shown or named. This file is never published.

The data is © OpenStreetMap contributors, under the Open Database Licence (ODbL) 1.0. Whatever is
made from it must say so, and must be offered under the same licence.

Only reading the extract needs the extra "osm". `closed` works without it.
"""

import hashlib
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from math import cos, hypot, radians
from pathlib import Path

import numpy as np
import requests

from .paths import work
from .wikidata import sensitive

EXTRACT = "india-latest.osm.pbf"
ADDRESS = f"https://download.geofabrik.de/asia/{EXTRACT}"
CREDIT = "© OpenStreetMap contributors, ODbL 1.0"
KM = 111.2  # in one degree of latitude

STATES = 36  # states and union territories
CLOSED_STATES = (
    "Jammu and Kashmir",
    "Ladakh",
    "Arunachal Pradesh",
    "Assam",
    "Manipur",
    "Meghalaya",
    "Mizoram",
    "Nagaland",
    "Sikkim",
    "Tripura",
)
# Nothing is shown this near to a land border, in km
BORDERS = {"Pakistan": 100, "China": 100, "Nepal": 25, "Bhutan": 25, "Bangladesh": 25, "Myanmar": 25}
# The box around a light reaches 2.2 km from its middle, so a light this near can come from the site
NEAR_SITE = 2
COASTAL_WATERS = 22  # 12 nautical miles. Outlines of states end at the beach, harbours do not
UNKNOWN_SIZE = 2  # of a cantonment or a base of which only the middle is known: some km in each direction

PLACES = ("city", "town", "village", "suburb", "quarter", "neighbourhood")

# What can shine at night: the kind, the tags that say so, and the smallest area in hectares.
# The first line that fits counts.
KINDS = (
    ("solar park", {"plant:source": ("solar",)}, 0),
    ("wind park", {"plant:source": ("wind",)}, 0),
    ("power station", {"power": ("plant",)}, 0),
    ("substation", {"power": ("substation",)}, 2),
    ("refinery", {"industrial": ("refinery", "oil_refinery")}, 0),
    ("oil and gas", {"industrial": ("oil", "gas", "oil_storage", "petroleum_terminal", "wellsite")}, 1),
    ("oil and gas", {"man_made": ("petroleum_well", "offshore_platform")}, 0),
    ("steel works", {"industrial": ("steelmaking", "steel_mill"), "product": ("steel",)}, 0),
    ("cement works", {"industrial": ("cement", "cement_factory"), "product": ("cement",)}, 0),
    ("mine", {"industrial": ("mine",), "man_made": ("mineshaft",)}, 0),
    ("quarry", {"landuse": ("quarry",)}, 2),
    ("airport", {"aeroway": ("aerodrome",)}, 0),
    ("harbour", {"landuse": ("port", "harbour"), "industrial": ("port",), "seamark:type": ("harbour",)}, 0),
    ("dam", {"waterway": ("dam",)}, 0),
    ("stadium", {"leisure": ("stadium",)}, 1),
    ("university", {"amenity": ("university",)}, 2),
    ("railway yard", {"landuse": ("railway",), "railway": ("yard",)}, 2),
    ("place of worship", {"amenity": ("place_of_worship",), "landuse": ("religious",)}, 1),
    ("factory", {"man_made": ("works",), "industrial": ("factory",)}, 0),
    ("industrial area", {"landuse": ("industrial",)}, 2),
    ("construction site", {"landuse": ("construction",)}, 2),
)
# Works and industrial areas often say what they are only in their name
NAMED = (
    ("steel works", r"\b(steels?|ispat|sponge iron)\b"),
    ("cement works", r"\bcements?\b"),
    ("refinery", r"(?<!sugar )\brefinery\b"),
    ("power station", r"\b(thermal|super critical|power (plant|station|project))\b"),
)

# What is never named, by its tags and by the words in its name. Many barracks and jails have no tag.
# Makers of weapons, explosives, warships and military aircraft count as military land
CLOSED_TAGS = (
    ("a nuclear site", (("plant:source", "nuclear"), ("generator:source", "nuclear"))),
    ("a nuclear site", (("military", "nuclear_explosion_site"),)),
    ("a prison", (("amenity", "prison"),)),
    ("military land", (("landuse", "military"),)),
)
CLOSED_WORDS = {
    why: re.compile(rf"\b({words})\b", re.IGNORECASE)
    for why, words in {
        "a nuclear site": r"atomic|nuclear|uranium|heavy water|indian rare earths?|barc|npcil",
        "a prison": r"jail|prison|correctional home|karagar",
        "military land": r"(?<!salvation )army|air ?force|afs|navy|naval|nsry|ins (?!company)[a-z]{4,}|cantonment|cantt"
        r"|ordnance|ammunition|artillery|regiment(al)?|battalion|military|defen[cs]e|drdo|missile|crpf|bsf|cisf"
        r"|itbp|ssb|assam rifles|coast ?guard|radar|aeronautics|aeronautical|(?-i:HAL)"
        r"|bharat (dynamics|electronics)|(ship|dock)yards?|ship ?build(ers|ing)|tata advanced (systems|materials)"
        r"|dynamatic|astra microwave|midhani|mishra dhatu|brahmos|munitions?|explosives?",
        "a space centre": r"isro|space (research|cent(re|er)|port)|satellite cent(re|er)|rocket|propellant",
    }.items()
}
# Words count for land, works, offices and settlements. A church of the Salvation Army is just a church
WORDS_COUNT_FOR = ("landuse", "industrial", "power", "man_made", "office", "place", "boundary", "aeroway")


@dataclass(frozen=True)
class Thing:
    """One object of the map: its number (n, w or r for node, way or relation), its tags and its shape."""

    id: str
    tags: dict[str, str]
    shape: object  # a shapely geometry in degrees, longitude first

    @property
    def hectares(self) -> float:
        return self.shape.area * KM**2 * cos(radians(self.shape.centroid.y)) * 100


# --- reading the extract ---


def extract(folder: Path, session=requests) -> Path:
    """The extract of India. It is downloaded once: delete it to get a newer one."""
    kept = folder / EXTRACT
    if kept.exists():
        return kept
    folder.mkdir(parents=True, exist_ok=True)
    # "latest" moves on every day, but the file of the day keeps its name and its checksum
    today = session.head(ADDRESS, allow_redirects=True, timeout=60).url
    expected = session.get(f"{today}.md5", timeout=60).text.split()[0]
    part, found = kept.with_suffix(".part"), hashlib.md5()
    with session.get(today, stream=True, timeout=60) as reply, part.open("wb") as file:
        reply.raise_for_status()
        for block in reply.iter_content(1 << 20):
            file.write(block)
            found.update(block)
    if found.hexdigest() != expected:
        part.unlink()
        raise OSError(f"{today}: md5 is {found.hexdigest()}, expected {expected}")
    part.replace(kept)
    return kept


def select(source: Path, target: Path) -> None:
    """Copy what we need into a small file, together with the points it is made of."""
    import osmium
    from osmium.filter import IdFilter, InvertFilter, KeyFilter, TagFilter

    seats, done = {}, set()  # which districts and subdistricts are governed from a place
    districts = osmium.FileProcessor(source, osmium.osm.RELATION)
    for district in districts.with_filter(TagFilter(("admin_level", "5"), ("admin_level", "6"))):
        for member in district.members:
            if member.type == "n" and member.role == "admin_centre":
                seats.setdefault(member.ref, set()).add(district.tags.get("name"))
    pairs = [(key, value) for _, tags, _ in KINDS for key, values in tags.items() for value in values]
    pairs += [pair for _, closed_pairs in CLOSED_TAGS for pair in closed_pairs]
    pairs += [("place", value) for value in PLACES] + [("admin_level", "2"), ("admin_level", "4")]
    pairs += [("barrier", "toll_booth"), ("generator:source", "wind")]
    # A filter passes what fits all its parts, so "one of these" is "not (none of these)"
    either = InvertFilter(
        InvertFilter(TagFilter(*pairs)),
        InvertFilter(KeyFilter("military")),
        InvertFilter(KeyFilter("name"), KeyFilter("amenity", *WORDS_COUNT_FOR)),
    )
    with osmium.BackReferenceWriter(target, ref_src=source, overwrite=True) as small:
        for node in osmium.FileProcessor(source, osmium.osm.NODE).with_filter(IdFilter(seats)):
            tags = dict(node.tags)
            if _is_town(tags, seats[node.id]):
                small.add_node(node.replace(tags={"place": "town"} | tags | {"seat": "yes"}))
                done.add(node.id)
        for thing in osmium.FileProcessor(source).with_filter(either):
            tags = dict(thing.tags)
            if thing.is_node() and (thing.id in done or tags.get("amenity") == "place_of_worship"):
                continue  # 39,000 of them are places of worship, and a point has no size
            if _wanted(tags) or (thing.is_relation() and _is_border(tags)):
                small.add(thing)


def _is_town(tags: dict[str, str], districts: set[str]) -> bool:
    """Whether a seat of these districts is a place. Some lost the tag that says so in a careless edit."""
    return "place" in tags or "wikidata" in tags or tags.get("name") in districts


def _wanted(tags: dict[str, str]) -> bool:
    settlement = tags.get("place") in PLACES and ("name" in tags or "name:en" in tags)
    many = tags.get("barrier") == "toll_booth" or tags.get("generator:source") == "wind"
    return bool(settlement or many or kind_of(tags) or why_closed(tags))


def _is_border(tags: dict[str, str]) -> bool:
    """Of a country, or of a state of India. Other countries' provinces are incomplete in the extract."""
    country, state = tags.get("admin_level") == "2", tags.get("ISO3166-2", "").startswith("IN-")
    return tags.get("boundary") == "administrative" and (country or (state and tags.get("admin_level") == "4"))


def read(path: Path) -> Iterator[Thing]:
    """Everything in the small file. A way that two countries share has the tag "border"."""
    import osmium
    import shapely

    relations, countries = [], {}
    for relation in osmium.FileProcessor(path, osmium.osm.RELATION):
        tags = dict(relation.tags)
        ways = [member.ref for member in relation.members if member.type == "w"]
        if tags.get("admin_level") == "2":
            countries[tags.get("name:en") or tags.get("name")] = set(ways)
        elif tags:
            relations.append((relation.id, tags, ways))
    members = {way for _, _, ways in relations for way in ways}
    india = countries.pop("India", set())

    lines, only_tagged = {}, osmium.filter.EmptyTagFilter().enable_for(osmium.osm.NODE)
    entities = osmium.osm.NODE | osmium.osm.WAY
    for thing in osmium.FileProcessor(path, entities).with_locations().with_filter(only_tagged):
        tags = dict(thing.tags)
        if thing.is_node():
            if tags:
                yield Thing(f"n{thing.id}", tags, shapely.Point(thing.lon, thing.lat))
            continue
        line = [(node.lon, node.lat) for node in thing.nodes if node.location.valid()]
        if len(line) < 2:
            continue
        if thing.id in members:
            lines[thing.id] = line
        if thing.id in india:
            for country, ways in countries.items():
                if thing.id in ways:
                    yield Thing(f"w{thing.id}", {"border": country}, shapely.LineString(line))
        if tags:
            yield Thing(f"w{thing.id}", tags, outline([line]) if line[0] == line[-1] else shapely.LineString(line))
    for number, tags, ways in relations:
        if found := [lines[way] for way in ways if way in lines]:
            yield Thing(f"r{number}", tags, outline(found))


def outline(lines: list, gap: float = 20):
    """The area inside these lines, or the lines themselves when they do not close.

    Edits leave gaps in long borders. A gap of less than `gap` km is closed by a straight line.
    """
    import shapely

    if len(lines) == 1 and lines[0][0] == lines[0][-1] and len(lines[0]) > 3:
        return shapely.make_valid(shapely.Polygon(lines[0]))
    merged = shapely.line_merge(shapely.MultiLineString(lines))
    pieces = [list(piece.coords) for piece in shapely.get_parts(merged)]
    rings = [piece for piece in pieces if piece[0] == piece[-1]]
    pieces = [piece for piece in pieces if piece[0] != piece[-1]]
    while pieces:
        ends = [(piece[end], number, end) for number, piece in enumerate(pieces) for end in (0, -1)]
        pairs = [(_km(a, b), i, j, s, t) for k, (a, i, s) in enumerate(ends) for b, j, t in ends[k + 1 :]]
        distance, i, j, s, t = min(pairs)
        if distance > gap:
            return shapely.MultiLineString(lines)
        if i == j:
            ring = pieces.pop(i)
            if len(ring) > 2:
                rings.append([*ring, ring[0]])
            continue
        first = pieces[i] if s == -1 else pieces[i][::-1]
        second = pieces[j] if t == 0 else pieces[j][::-1]
        pieces = [piece for number, piece in enumerate(pieces) if number not in (i, j)] + [first + second]

    # A ring inside a ring is a hole, a ring inside a hole is land again
    shells = shapely.make_valid(np.array([shapely.Polygon(ring) for ring in rings if len(ring) > 3]))
    if not len(shells):
        return shapely.MultiLineString(lines)
    inside, _ = shapely.STRtree(shells).query(shells, predicate="within")
    depth = np.bincount(inside, minlength=len(shells))
    area = shapely.Polygon()
    for level in range(1, depth.max() + 1):
        layer = shapely.union_all(shells[depth == level])
        area = area.union(layer) if level % 2 else area.difference(layer)
    return area


def _km(a: tuple[float, float], b: tuple[float, float]) -> float:
    return hypot((a[0] - b[0]) * cos(radians(a[1])), a[1] - b[1]) * KM


# --- what the tags mean ---


def kind_of(tags: dict[str, str]) -> str:
    """What stands there. An empty text: nothing that shines at night."""
    kind = next((kind for kind, fits, _ in KINDS if any(tags.get(key) in values for key, values in fits.items())), "")
    if kind in ("factory", "industrial area"):
        name = f"{tags.get('name', '')} {tags.get('name:en', '')}"
        return next((better for better, words in NAMED if re.search(words, name, re.IGNORECASE)), kind)
    return kind


def why_closed(tags: dict[str, str]) -> str:
    """Why this is never named. An empty text: it is an ordinary place."""
    for why, pairs in CLOSED_TAGS:
        if any(tags.get(key) == value for key, value in pairs):
            return why
    if "military" in tags:
        return "military land"
    if tags.get("amenity") in ("police", "research_institute") or any(key in tags for key in WORDS_COUNT_FOR):
        return sensitive_name(tags)
    return ""


def sensitive_name(tags: dict[str, str]) -> str:
    """Why the name or the operator should not be shown. An empty text: it may be."""
    name = f"{tags.get('name', '')} {tags.get('name:en', '')} {tags.get('operator', '')}"
    return next((why for why, words in CLOSED_WORDS.items() if words.search(name)), "")


def _large_enough(kind: str, thing: Thing) -> bool:
    if kind == "substation" and max(map(int, re.findall(r"\d+", thing.tags.get("voltage", "0"))), default=0) >= 110_000:
        return True
    smallest = next(hectares for name, _, hectares in KINDS if name == kind)
    if thing.shape.geom_type == "Point":
        return "name" in thing.tags  # nobody measured it, but somebody found it worth a name
    return thing.hectares >= smallest


# --- the three files ---


def main() -> None:
    import shapely

    folder = work() / "osm"
    source, small = extract(folder), folder / "selection.osm.pbf"
    select(source, small)

    places, sites, shut, borders, states, booths, turbines = [], [], [], [], {}, [], []
    for thing in read(small):
        tags = thing.tags
        if "border" in tags:
            borders.append(thing)
        elif _is_border(tags):
            states[tags.get("name:en") or tags["name"]] = thing.shape
        elif why := why_closed(tags):
            shut.append((why, thing))
        elif tags.get("barrier") == "toll_booth":
            booths.append(thing)
        elif tags.get("generator:source") == "wind":
            turbines.append(thing)
        elif (kind := kind_of(tags)) and _large_enough(kind, thing) and not sensitive_name(tags):
            sites.append(_site(kind, thing))
        if (tags.get("place") in PLACES or "seat" in tags) and ("name" in tags or "name:en" in tags):
            places.append(_place(thing))
    _check(states)
    by_hand = folder / "closed-by-hand.json"  # what no source marks. This public code must not name it
    unmarked = json.loads(by_hand.read_text()) if by_hand.exists() else []
    for site in sensitive(work() / "wikidata") + unmarked:
        circle = shapely.Point(site["lon"], site["lat"]).buffer(UNKNOWN_SIZE / KM)
        shut.append((site["why"], Thing("", {}, circle)))
    sites += _groups("toll plaza", booths, km=0.5, least=1) + _groups("wind park", turbines, km=2, least=10)

    made = {"made": date.today().isoformat(), "from": f"OpenStreetMap, {_day_of(source)}", "credit": CREDIT}
    write(folder / "closed.json", made | {"areas": _closed_areas(states, borders, shut)})
    write(folder / "states.json", made | {"areas": [_area(name, states[name], 0, 0.002) for name in sorted(states)]})

    _add_states(places, states)
    _add_states(sites, states, reach=COASTAL_WATERS)
    # A site is listed only when it is outside all closed areas. It may stand beside a fence, not behind it
    fences = shapely.STRtree([_solid(thing.shape) for _, thing in shut])
    middles = shapely.points([site["lon"] for site in sites], [site["lat"] for site in sites])
    behind = set(fences.query(middles, predicate="within")[0].tolist())
    sites = [
        site
        for number, site in enumerate(sites)
        if number not in behind
        and site["state"] not in ("", *CLOSED_STATES)
        and not closed(site["lat"], site["lon"], sites=False)
    ]
    write(folder / "sites.json", made | {"sites": sites})
    write(folder / "places.json", made | {"places": [place for place in places if place["state"]]})


def _day_of(source: Path) -> str:
    import osmium

    return osmium.io.Reader(str(source)).header().get("osmosis_replication_timestamp")[:10]


def write(path: Path, content: dict) -> None:
    """In one step, because other programs may read the file at the same time."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps(content, ensure_ascii=False, separators=(",", ":")))
    part.replace(path)


def _check(states: dict) -> None:
    """Better no file than a closed state that is open because somebody broke its outline."""
    whole = {name for name, shape in states.items() if shape.area > 0}
    if len(whole) != STATES:
        raise ValueError(f"{len(whole)} of {STATES} states have an outline")
    if missing := set(CLOSED_STATES) - whole:
        raise ValueError(f"no outline of {', '.join(sorted(missing))}")


def _add_states(entries: list[dict], states: dict, reach: float = 0) -> None:
    """The state around each place. What lies outside gets the nearest one, up to `reach` km away."""
    import shapely

    lons, lats = (np.array([entry[key] for entry in entries], float) for key in ("lon", "lat"))
    for entry in entries:
        entry["state"] = ""
    for name, shape in states.items():
        shapely.prepare(shape)
        for number in np.flatnonzero(shapely.contains_xy(shape, lons, lats)):
            entries[number]["state"] = name
    outside = np.array([number for number, entry in enumerate(entries) if not entry["state"]], int)
    if reach and len(outside):
        tree, names = shapely.STRtree(list(states.values())), list(states)
        points = shapely.points(lons[outside], lats[outside])
        found = tree.query_nearest(points, max_distance=reach / KM, all_matches=False)
        for point, state in found.T:
            entries[outside[point]]["state"] = names[state]


def _place(thing: Thing) -> dict:
    tags, middle = thing.tags, thing.shape.centroid
    name = tags.get("name") or tags["name:en"]
    keys = [key for key in tags if re.fullmatch(r"(old|alt|loc|int|official|short)_name(:en)?(_\d+)?", key)]
    others = [other.strip() for key in sorted(keys) for other in tags[key].split(";")]
    old = [other.strip() for key in sorted(keys) if key.startswith("old") for other in tags[key].split(";")]
    found = {
        "osm": thing.id,
        "kind": tags["place"],
        "name": name,
        "english": tags.get("name:en"),
        "kannada": tags.get("name:kn"),
        "hindi": tags.get("name:hi"),
        "other": [other for other in dict.fromkeys(others) if other and other != name],
        "old": [other for other in dict.fromkeys(old) if other and other != name],
        "people": int(re.sub(r"\D", "", tags.get("population", "").split(".")[0]) or 0),
        "wikidata": tags.get("wikidata"),
        "seat": tags.get("seat") == "yes",
    }
    return {key: value for key, value in found.items() if value} | {
        "lat": round(middle.y, 5),
        "lon": round(middle.x, 5),
    }


def _site(kind: str, thing: Thing) -> dict:
    tags, middle = thing.tags, thing.shape.centroid
    return {
        "osm": thing.id,
        "kind": kind,
        "name": tags.get("name:en") or tags.get("name", ""),
        "operator": tags.get("operator", ""),
        "since": tags.get("start_date", ""),
        "wikidata": tags.get("wikidata", ""),
        "lat": round(middle.y, 4),
        "lon": round(middle.x, 4),
        "hectares": round(thing.hectares, 1),
        "box": [round(edge, 4) for edge in thing.shape.bounds],
    }


def _groups(kind: str, things: list[Thing], km: float, least: int) -> list[dict]:
    """Things nearer to each other than this many km become one site, if there are enough of them."""
    import shapely

    if not things:
        return []
    middles = np.array([thing.shape.centroid for thing in things])
    around = shapely.get_parts(shapely.union_all(shapely.buffer(middles, km / KM / 2)))
    groups = {}
    for area, number in zip(*shapely.STRtree(middles).query(around, predicate="contains"), strict=True):
        groups.setdefault(area, []).append(things[number])
    return [
        _site(kind, Thing(group[0].id, _shared(group), shapely.multipoints([t.shape.centroid for t in group])))
        for group in groups.values()
        if len(group) >= least
    ]


def _shared(group: list[Thing]) -> dict[str, str]:
    """The first name, operator and so on that one of them has."""
    tags = {}
    for thing in group:
        tags = thing.tags | tags
    return tags


def _solid(shape):
    """Something with an inside: a fence that does not close still has land behind it."""
    return shape if shape.area else shape.convex_hull


def _closed_areas(states: dict, borders: list[Thing], shut: list[tuple[str, Thing]]) -> list[dict]:
    """Every closed area. They are checked in this order."""
    import shapely

    areas = [_area(f"in {name}", states[name], 0, 0.002) for name in CLOSED_STATES]
    areas.append(_area("outside India", shapely.union_all(list(states.values())), COASTAL_WATERS, 0.002, outside=True))
    for country, km in BORDERS.items():
        if lines := [thing.shape for thing in borders if thing.tags["border"] == country]:
            line = shapely.line_merge(shapely.union_all(lines))
            areas.append(_area(f"within {km} km of the border with {country}", line, km, 0.002))
    return areas + [_area(why, _solid(thing.shape), NEAR_SITE, 0.0002, site=True) for why, thing in shut]


def _area(why: str, shape, km: float, fine: float, **more) -> dict:
    """An area as the lines of its edge, `fine` degrees from the true one at most."""
    import shapely

    shape = shapely.simplify(shape, fine)
    edges = shape if shape.geom_type.endswith(("LineString", "Point")) else shape.boundary
    lines = [np.round(part.coords, 4).tolist() for part in shapely.get_parts(edges)]
    return {"why": why, "km": km, "box": [round(edge, 4) for edge in shape.bounds], "lines": lines} | more


# --- asking ---


def closed(lat: float, lon: float, sites: bool = True) -> str | None:
    """Why this place is never shown or named. None: it may be.

    With `sites=False` only whole regions count: states, borders and other countries. Ask this way
    for a town, because a town is not closed when there are barracks or a prison in it.
    """
    fitting = (area["why"] for area in _around(lat, lon) if (sites or not area.get("site")) and _fits(area, lat, lon))
    return next(fitting, None)


def on_closed_land(lat: float, lon: float) -> bool:
    """Whether this very point is on military, prison or nuclear land. `closed` also counts what is beside it."""
    return any(area.get("site") and _fits(area | {"km": 0}, lat, lon) for area in _around(lat, lon))


def room(lat: float, lon: float, most: float) -> float:
    """How many km a square around this place can reach to each side before it touches a closed site. `most` at most."""
    path = work() / "osm" / "closed.json"
    here, scale = np.array([lon, lat]), (KM * cos(radians(lat)), KM)
    for area in _areas(path, path.stat().st_mtime_ns)[0]:
        west, south, east, north = area["box"]
        away = max(west - lon, lon - east) * scale[0], max(south - lat, lat - north) * scale[1]
        if area.get("site") and max(away) < most:
            a, b = (area["from"] - here) * scale, (area["to"] - here) * scale
            most = 0 if area["ring"] and _surrounded(a, b) else min(most, _reach(a, b))
    return most


def state_of(lat: float, lon: float) -> str:
    """The state in which a place is. An empty text: it is in the sea or in another country."""
    return next((area["why"] for area in _around(lat, lon, "states.json") if _fits(area, lat, lon)), "")


def _around(lat: float, lon: float, file: str = "closed.json") -> list[dict]:
    """The areas in a file that can matter for this place."""
    path = work() / "osm" / file
    areas, (west, south, east, north) = _areas(path, path.stat().st_mtime_ns)
    near = (west <= lon) & (lon <= east) & (south <= lat) & (lat <= north)
    return [areas[number] for number in np.flatnonzero(near)]


@lru_cache(maxsize=2)
def _areas(path: Path, _changed: int) -> tuple[list[dict], np.ndarray]:
    """The areas in a file, and how far around the map each of them can matter."""
    areas, reach = json.loads(path.read_text())["areas"], []
    for area in areas:
        steps = [np.array(line if len(line) > 1 else line * 2, float) for line in area.pop("lines")]
        area["ring"] = all((line[0] == line[-1]).all() for line in steps)  # a border is an open line
        area["from"] = np.concatenate([line[:-1] for line in steps])
        area["to"] = np.concatenate([line[1:] for line in steps])
        west, south, east, north = area["box"]
        up = area["km"] / KM
        right = up / cos(radians(north + up))
        everywhere = (-180, -90, 180, 90)
        reach.append(everywhere if area.get("outside") else (west - right, south - up, east + right, north + up))
    return areas, np.array(reach).T


def _fits(area: dict, lat: float, lon: float) -> bool:
    here, scale = np.array([lon, lat]), (KM * cos(radians(lat)), KM)
    a, b = (area["from"] - here) * scale, (area["to"] - here) * scale  # in km, seen from here
    inside = area["ring"] and _surrounded(a, b)
    if inside or not area["km"]:
        return inside and not area.get("outside")
    way = b - a
    along = np.clip(-(a * way).sum(1) / np.maximum((way**2).sum(1), 1e-12), 0, 1)
    near = np.hypot(*(a + way * along[:, None]).T).min() <= area["km"]
    return bool(near != area.get("outside", False))


def _reach(a: np.ndarray, b: np.ndarray) -> float:
    """How far a square around us can reach to each side before it touches one of the lines from `a` to `b`."""
    (x, y), (right, up) = a.T, (b - a).T
    # The larger one of |x| and |y| is smallest where both are equal, or at the end of the line that is nearer to there
    moments = [(y - x, right - up), (-x - y, right + up)]
    at = np.array([np.divide(part, all_, out=0 * x, where=all_ != 0) for part, all_ in moments]).clip(0, 1)
    return float(np.maximum(abs(x + at * right), abs(y + at * up)).min())


def _surrounded(a: np.ndarray, b: np.ndarray) -> bool:
    """A line to the east crosses the edge of an area an odd number of times when we are inside it."""
    up = (a[:, 1] > 0) != (b[:, 1] > 0)
    crossing = a[up, 0] - a[up, 1] * (b[up, 0] - a[up, 0]) / (b[up, 1] - a[up, 1])
    return bool((crossing > 0).sum() % 2)


if __name__ == "__main__":
    main()
