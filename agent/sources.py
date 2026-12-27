"""Where the rows of the atlas come from: the map, open lists of works and airports, villages and applications.

`python -m agent.sources` downloads what is missing and writes work/atlas.db. It needs the files that
`python -m pipeline.osm` makes, because nothing on closed land may get into the atlas: what is not in
there, no tool can say.
"""

import csv
import json
import re
import zipfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import chain
from pathlib import Path

import requests

from pipeline.geonames import GONE, PLACES, SHELF, rows
from pipeline.osm import CLOSED_STATES, closed, extract, sensitive_name
from pipeline.paths import work

from .atlas import Atlas, build

CREDITS = {
    "OpenStreetMap": "© OpenStreetMap contributors, ODbL 1.0",
    "Global Energy Monitor": "Global Energy Monitor, CC BY 4.0",
    "OurAirports": "OurAirports, public domain",
    "GeoNames": "GeoNames, CC BY 4.0",
    "PARIVESH": "PARIVESH, Government of India, collected by github.com/Vonter, ODbL 1.0",
}


@dataclass(frozen=True)
class List:
    """One list of Global Energy Monitor: where a copy of it is, and what its columns are called."""

    address: str
    sheet: str
    kind: str
    name: str = "Plant name (English)"
    start: str = "Start date"
    status: str = "Operating status"
    owner: str = "Owner (English)"
    link: str = "GEM wiki page"
    country: str = "Country/area"
    place: tuple[str, ...] = ("Coordinates",)
    parts: str = ""  # another sheet, where every part of a works has its own status and start


POSITION = ("Latitude", "Longitude")
PLANT = "GEM plant ID"  # the column that both sheets have
_POWER, _WORKS = "https://tubcloud.tu-berlin.de/s/", "https://data.pypsa.org/workflows/eur/"
LISTS = {
    "coal": List(
        f"{_POWER}xyZSXcd4QNSzDsy/download/Global-Coal-Plant-Tracker-July-2026.xlsx",
        *("Units", "power station", "Plant name", "Start year", "Status", "Owner", "Wiki URL", "Country/Area", POSITION),
    ),
    "hydro": List(
        f"{_POWER}feKWmAfzPtHPHN2/download/Global-Hydropower-Tracker-March-2026.xlsx",
        *("Data", "power station", "Project Name", "Start Year", "Status", "Owner", "Wiki URL", "Country/Area 1", POSITION),
    ),
    "solar": List(
        f"{_POWER}Lx8KRcKBMPd2QrZ/download/Global-Solar-Power-Tracker-February-2026.xlsx",
        *("Utility-Scale (1 MW+)", "solar park", "Project Name", "Start year", "Status", "Owner", "Wiki URL"),
        *("Country/Area", POSITION),
    ),
    "cement": List(
        f"{_WORKS}gem_gcct/july-2026-v1/Plant-level-data-Global-Cement-and-Concrete-Tracker-July-2026-Standard-Copy-V1.xlsx",
        *("Final data", "cement works"),
    ),
    "steel": List(
        f"{_WORKS}gem_gspt/september-2026-v1/gem-download.zip",
        *("Plant data", "steel works"),
        status="Status",
        owner="Owner",
        parts="Plant capacities and status",
    ),
    "chemicals": List(
        f"{_WORKS}gem_gct/november-2026-v1/Plant-level-data-Global-Chemicals-Tracker-November-2026-V1.xlsx",
        *("Plant Data", "factory", "Plant Name (English)", "Start Date | Year", "Operating Status"),
        link="GEM Wiki Page",
        country="Country/Area",
    ),
}
# The others are only announced or were given up. The first word counts for works with several parts
BUILT = ("operating", "operating pre-retirement", "construction", "mothballed", "idled", "retired")

AIRPORTS = "https://davidmegginson.github.io/ourairports-data/airports.csv"
APPLICATIONS = "https://raw.githubusercontent.com/Vonter/india-environmental-approvals/main/csv/Projects.csv"
SMALLEST = 5  # hectares. A smaller plot does not shine into space
LARGEST = 5000  # hectares. Whoever wrote more than that meant square metres
# Dug from river beds by day, without lamps
SAND = re.compile(r"\b(sand|bajri|m[ou]rr?um|river ?bed)\b", re.IGNORECASE)
# A private person who wants to build is nobody's business here
_FIRM = (
    r"ltd|limited|pvt|llp|inc|co|company|corp|corporation|nigam|board|authority|department|dept|ministry|council"
    r"|railways?|university|institute|trust|society|parishad|undertaking|steels?|cements?|industr(?:y|ies)|mission"
)
COMPANY = re.compile(rf"\b({_FIRM})\b", re.IGNORECASE)
# Papers of companies name persons all the same: "Lease of Smt. Rao", "S/o Mohan Rao", "Partner: R. Rao", "by Sri Rao".
# Shri and Sri also begin the names of companies, temples, towns and districts. A paper too many may be lost, but
# only patterns look for persons, so one that is written in another way stays
_NAME = r"[A-Z][\w.]*[ .]+[A-Z]"  # two words, or an initial and a word
_OTHERS = (
    rf"(?i:{_FIRM}|private|power|agro|infra\w*|metals?|minerals|estates?|constructions?|enterprises|hospital|college"
    r"|temple|devasthan\w*|dist\w*|street|road|sahib)"
)
PERSON = re.compile(
    r"\b(Mrs?|MRS?|Smt|SMT)\b\.? ?[A-Z]"
    r"|\b[SDW] ?/ ?[oO]\b\.? *[A-Z]"
    rf"|\b(Partner|Director|Owner|Proprietor)\b[ :.,-]{{1,4}}(?!General ){_NAME}"
    r"|\b(Ltd|LLP)\b\.? through [A-Z][a-z]+ [A-Z][a-z]+"
    r"|(?<!M/[sS]\. )(?<!M/[sS] )\b(Shri|Sri|Sh|SHRI|SRI)\b\.? ?(?!Lanka|Ganganagar|Muktsar|Sath?ya)"
    rf"(?!([A-Z&][\w.&'-]*,? )+{_OTHERS}\b){_NAME}"
)

ROADS = {"motorway": "expressway", "trunk": "national highway", "primary": "state highway"}
EXIT = "motorway_junction"
FINE = 0.0003  # degrees, about 30 m: how far a simpler line may be from the road


def fetch(address: str, file: Path, session=requests) -> Path:
    """The file from this address. It is downloaded once: delete it to get a newer one."""
    if not file.exists():
        reply = session.get(address, timeout=300)
        reply.raise_for_status()
        file.parent.mkdir(parents=True, exist_ok=True)
        part = file.with_name(f"{file.name}.part")
        part.write_bytes(reply.content)
        part.replace(file)
    return file


def _year(written) -> int | None:
    found = re.search(r"\b(19|20)\d\d\b", str(written))
    return int(found[0]) if found else None


def _line(text) -> str:
    return " ".join(str(text or "").split())


def _open(things: Iterable[dict]) -> Iterator[dict]:
    """Only what may be shown. The point that the map gives to a large area can lie beside its middle: look at both."""
    for one in things:
        west, south, east, north = one["box"]
        spots = (one["lat"], one["lon"]), ((south + north) / 2, (west + east) / 2)
        if not sensitive_name(one) and not any(closed(*spot) for spot in spots):
            yield one


def _thing(source: str, kind: str, name: str, lat: float, lon: float, **more) -> dict:
    empty = {"operator": "", "since": None, "status": "", "hectares": 0, "link": ""}
    place = {"lat": lat, "lon": lon, "box": [lon, lat, lon, lat]}
    return {"source": source, "kind": kind, "name": name} | empty | more | {key: more.get(key, place[key]) for key in place}


# --- things ---


def on_the_map(sites: Iterable[dict]) -> Iterator[dict]:
    """The sites that pipeline.osm found. Many have no name."""
    words = {"n": "node", "w": "way", "r": "relation"}
    for one in sites:
        link = f"https://www.openstreetmap.org/{words[one['osm'][0]]}/{one['osm'][1:]}"
        facts = {key: one[key] for key in ("operator", "hectares", "box")} | {"since": _year(one["since"]), "link": link}
        yield from _open([_thing("OpenStreetMap", one["kind"], one["name"], one["lat"], one["lon"], **facts)])


def works(file: Path, which: List) -> Iterator[dict]:
    """The works of one list that somebody built. All parts of one works are one thing."""
    whole = {}
    for row in _table(file, which):
        place = ",".join(str(row[column]) for column in which.place).split(",")
        status = _line(row[which.status]).casefold()
        if str(row[which.country]) != "India" or status not in BUILT or len(place) != 2 or "None" in place:
            continue
        lat, lon = map(float, place)
        name = _line(row[which.name])
        facts = {
            "operator": re.sub(r"\s*\[[^]]*]", "", _line(row[which.owner])),
            "since": _year(row[which.start]),
            "status": status,
            "link": _line(row[which.link]),
        }
        parts = whole.setdefault((name, round(lat, 2), round(lon, 2)), [])
        parts.append(_thing("Global Energy Monitor", which.kind, name, lat, lon, **facts))
    for parts in whole.values():
        best = min(parts, key=lambda part: BUILT.index(part["status"]))
        same = [part for part in parts if (part["status"] == "construction") == (best["status"] == "construction")]
        yield from _open([best | {"since": min((part["since"] for part in same if part["since"]), default=None)}])


def _table(file: Path, which: List) -> Iterator[dict]:
    """The rows of a list, one for each part of a works."""
    from openpyxl import load_workbook

    if file.suffix == ".zip":
        with zipfile.ZipFile(file) as archive:
            name = next(name for name in archive.namelist() if Path(name).name.startswith("Plant-level data"))
            file = file.with_name("plants.xlsx")
            file.write_bytes(archive.read(name))
    book, said = load_workbook(file, read_only=True), {which.start, which.status}
    about = {which.name, which.owner, which.link, which.country, *which.place}
    if not which.parts:
        yield from _sheet(book, which.sheet, about | said)
        return
    plants = {row[PLANT]: row for row in _sheet(book, which.sheet, about | {PLANT})}
    for part in _sheet(book, which.parts, said | {PLANT}):
        if plant := plants.get(part[PLANT]):
            yield plant | {column: part[column] for column in said}


def _sheet(book, name: str, wanted: set[str]) -> Iterator[dict]:
    head = None
    for row in book[name].iter_rows(values_only=True):
        if head:
            yield dict(zip(head, row, strict=False))
        elif wanted <= set(row):
            head = row
    if not head:
        raise ValueError(f"the list has changed: no row of {name} has {', '.join(sorted(wanted))}")


def airports(file: Path) -> Iterator[dict]:
    """Airports and places where helicopters land. These often carry the name of the works around them."""
    with file.open(encoding="utf-8", newline="") as table:
        for row in csv.DictReader(table):
            kind = {"heliport": "heliport", "closed": None, "seaplane_base": None}.get(row["type"], "airport")
            if row["iso_country"] == "IN" and kind:
                lat, lon = float(row["latitude_deg"]), float(row["longitude_deg"])
                link = row["wikipedia_link"] or row["home_link"]
                yield from _open([_thing("OurAirports", kind, _line(row["name"]), lat, lon, link=link)])


# --- roads ---


def roads(source: Path, small: Path) -> Iterator[dict]:
    """Expressways with their exits, national and state highways, also those that are being built.

    Reading the large map takes ten minutes, so the roads are kept in a small one. Delete that to get newer ones.
    """
    import osmium
    import shapely
    from osmium.filter import EmptyTagFilter, TagFilter

    if not small.exists():
        pairs = [("highway", word) for word in (*ROADS, EXIT, "construction")]
        part = small.with_name(f"part-{small.name}")
        with osmium.BackReferenceWriter(part, ref_src=source, overwrite=True) as chosen:
            for thing in osmium.FileProcessor(source).with_filter(TagFilter(*pairs)):
                if _road(dict(thing.tags))[0]:
                    chosen.add(thing)
        part.replace(small)
    # Most points only give a road its shape. They have no tags and are not worth a look
    for thing in (
        osmium.FileProcessor(small, osmium.osm.NODE | osmium.osm.WAY).with_locations().with_filter(EmptyTagFilter())
    ):
        tags = dict(thing.tags)
        kind, status = _road(tags)
        if not kind:
            continue
        if thing.is_node():
            points = [[thing.lon, thing.lat]] * 2
        else:
            line = [(node.lon, node.lat) for node in thing.nodes if node.location.valid()]
            if len(line) < 2:
                continue
            points = shapely.get_coordinates(shapely.simplify(shapely.LineString(line), FINE)).tolist()
        name = tags.get("name:en") or tags.get("name", "")
        yield {"kind": kind, "name": name, "ref": tags.get("ref", ""), "status": status, "points": points}


def _road(tags: dict[str, str]) -> tuple[str, str]:
    word = tags.get("highway")
    if word == "construction":
        return ROADS.get(tags.get("construction"), ""), "construction"
    return "highway exit" if word == EXIT else ROADS.get(word, ""), ""


# --- villages and applications ---


def villages(folder: Path) -> Iterator[dict]:
    """Every inhabited place of GeoNames, with its district and its state. Barracks are no village."""
    states, districts = (
        dict(line.split("\t")[:2] for line in fetch(SHELF + name, folder / name).read_text(encoding="utf-8").splitlines())
        for name in ("admin1CodesASCII.txt", "admin2Codes.txt")
    )
    for row in rows(PLACES, folder, requests):
        if row[6] == "P" and row[7] not in GONE and not sensitive_name({"name": f"{row[1]} {row[2]}"}):
            state = f"IN.{row[10]}"
            place = {"district": districts.get(f"{state}.{row[11]}", ""), "state": states.get(state, "")}
            yield {"name": row[2] or row[1], "lat": float(row[4]), "lon": float(row[5])} | place


def applications(file: Path) -> Iterator[dict]:
    """Who asked the government for permission to build or enlarge something, from 2022 on."""
    csv.field_size_limit(1 << 24)
    with file.open(encoding="utf-8", newline="") as table:
        for row in csv.DictReader(table):
            company, name = _line(row["Organization Name"]), _line(row["Project Name"])
            about = _line(row["Project Description"])
            text = about if about.startswith(name) else f"{name}. {about}"
            hectares = float(row["Project Land Requirement (Hectares)"] or 0)
            state = _line(row["State"])
            wanted = hectares >= SMALLEST and COMPANY.search(company) and not SAND.search(name) and not PERSON.search(text)
            shown = _plain(state) not in map(_plain, CLOSED_STATES) and not sensitive_name({"name": f"{text} {company}"})
            if wanted and shown:
                yield {
                    "title": name,
                    "text": text[:600],
                    "company": company,
                    "number": row["Proposal Number"],
                    "date": row["Application Date"][:10],
                    "hectares": hectares if hectares <= LARGEST else 0,
                    "district": _line(row["District"]),
                    "state": state,
                    "link": row["proposal_url"],
                }


def _plain(state: str) -> str:
    return state.casefold().replace("&", "and")


# --- all of it ---


def main() -> None:
    def kept(address: str) -> Path:
        return fetch(address, work() / "lists" / address.rsplit("/", 1)[1])

    osm, file = work() / "osm", work() / "atlas.db"
    sites = json.loads((osm / "sites.json").read_text())["sites"]
    lists = (works(kept(one.address), one) for one in LISTS.values())
    build(
        file,
        things=chain(on_the_map(sites), *lists, airports(kept(AIRPORTS))),
        roads=roads(extract(osm), osm / "roads.osm.pbf"),
        villages=villages(work() / "geonames"),
        applications=applications(kept(APPLICATIONS)),
        credits=CREDITS,
    )
    print(", ".join(f"{number} {table}" for table, number in Atlas(file).size().items()))


if __name__ == "__main__":
    main()
