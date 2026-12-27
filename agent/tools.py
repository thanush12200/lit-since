"""What can be looked up about a place. Every tool gives records, and `what` is the one line that a model reads."""

import re
from itertools import chain
from typing import TypedDict

from .atlas import Atlas

FAR = 3  # km. The light of a large works lies up to this far from what the map calls its place
BESIDE = 1  # km. So far a road can be from its light
VILLAGES = 5  # km
AROUND = 25  # km. Papers name the village, and also its town
MOST = 12  # records. A small model gets lost in more
FORM = re.compile(r"\b(m s|ms|pvt|private|ltd|limited|llp)\b| ")  # does not tell one company from another
SHORTEST = 4  # letters. Shorter names of villages are also ordinary words
# Who writes this in an application has works already
OLD = re.compile(
    r"\b(exist|expan|enlarg|moderni|enhanc|augment|amend|upgrad|uprat|renewal|modif|operational)", re.IGNORECASE
)
# So begins an article about a village or a district: "Virul is a small market town in ..."
TOWN = re.compile(
    r"\bis (an?|one of the) ((?!(in|of|at|near|the|serving)\b)[\w-]+ ){0,3}"
    r"(village|town|tehsil|city|cities|districts?|subdivision|community development block)\b"
)


class Record(TypedDict):
    """One thing that a tool found."""

    what: str
    says: str  # its own names, one after the other. An answer has to be among them
    quote: str  # what somebody wrote about it. No word of it is a name, whatever it says
    places: str  # villages, towns and districts that its names mention
    source: str
    kind: str
    name: str
    since: int | None
    status: str
    km: float | None
    spot: list[float] | None  # latitude and longitude of what does not come from the atlas
    link: str


def around(atlas: Atlas, lat: float, lon: float, km: float = FAR, most: int = MOST) -> list[Record]:
    """What stands around the place, the nearest first. When it is too much, things without a name go first."""
    found = atlas.things(lat, lon, km)
    named = [one for one in found if one["name"]][:most]
    nameless = [one for one in found if not one["name"]][: most - len(named)]
    return [record_of(one) for one in found if one in named or one in nameless]


def big_roads(atlas: Atlas, lat: float, lon: float, km: float = BESIDE, most: int = MOST) -> list[Record]:
    """Expressways with their exits, national and state highways beside the place."""
    found = []
    for one in atlas.roads(lat, lon, km)[:most]:
        said = _joined(one["kind"], one["ref"], _quoted(one["name"]))
        found.append(record(one | {"name": _joined(one["ref"], one["name"])}, "OpenStreetMap", said, _state(one)))
    return found


def villages_near(atlas: Atlas, lat: float, lon: float, km: float = VILLAGES, most: int = 8) -> list[Record]:
    """The villages around the place, with their district and state."""
    return [
        record(one | {"kind": "village"}, "GeoNames", f"village {_quoted(one['name'])} in {one['district']}, {one['state']}")
        for one in atlas.villages(lat, lon, km)[:most]
    ]


def applications(atlas: Atlas, lat: float, lon: float, most: int = 6) -> list[Record]:
    """Who asked the government for permission to build or enlarge something here, since 2022.

    The papers have no position. One belongs to this place when it names a village nearby and also the
    town or the district around it, because many villages have the same name.
    """
    near = atlas.villages(lat, lon, VILLAGES)
    villages = {_words(one["name"]): one for one in reversed(near) if len(one["name"]) >= SHORTEST}
    places = {_words(one["name"]) for one in atlas.villages(lat, lon, AROUND) if len(one["name"]) >= SHORTEST}
    districts = {_words(one["district"]) for one in near if one["district"]}
    states = sorted({one["state"] for one in near})
    papers = []
    for paper in chain.from_iterable(atlas.applications(villages, state, most=200) for state in states):
        text = f"{_words(paper['text'])} "
        named = {place for place in places | districts if f"{place} " in text}
        named |= districts & {_words(paper["district"])}
        if (here := [villages[one] for one in named & villages.keys()]) and len(named) > 1:
            village = min(here, key=lambda one: one["km"])
            mentioned = " ".join(sorted({*"".join(named).split(), *_words(paper["state"]).split()}))
            facts = {"village": village["name"], "km": village["km"], "places": mentioned, "fits": len(named)}
            papers.append(paper | facts)
    by_company: dict[str, list[dict]] = {}  # many ask several times for the same works
    for paper in sorted(papers, key=lambda one: (-one["fits"], -one["hectares"], one["number"])):
        by_company.setdefault(FORM.sub("", _words(paper["company"])), []).append(paper)
    return [_paper(same) for same in by_company.values()][:most]


def only_neighbour(record: Record) -> bool:
    """These lights are far from towns, so a village, a town or a district is not what shines."""
    return record["kind"] == "village" or (record["kind"] == "article" and bool(TOWN.search(record["quote"].split(". ")[0])))


def _words(text: str) -> str:
    """The words of a text alone, with a space before each. So "Pul" is not found in "Pulgaon"."""
    return "".join(f" {word}" for word in re.findall(r"\w+", text.casefold()))


def _joined(*parts: str) -> str:
    return " ".join(filter(None, parts))


def _size(one: dict) -> str:
    size = round(one["hectares"])
    return f"{size} hectare{'s' * (size > 1)}" if one["hectares"] >= 1 else ""


def _quoted(name: str) -> str:
    return f'"{name}"' if name else ""


def _state(one: dict) -> str:
    since, status = one.get("since"), one["status"]
    if status == "construction":
        return f"under construction until {since}" if since else "under construction"
    return _joined(status, f"since {since}" if since else "")


def record_of(one: dict) -> Record:
    """A row of the atlas as a record."""
    said = f"{one['kind']} {_quoted(one['name']) or 'without a name'}"
    if one["operator"] and one["operator"] != one["name"]:
        said += f" ({one['operator']})"
    return record(one, one["source"], said, _state(one), _size(one))


def _paper(papers: list[dict]) -> Record:
    """What one company asked for here, in the words of the paper that fits best. `since` is when it asked first."""
    paper = papers[0]
    years = sorted({one["date"][:4] for one in papers})
    old = any(OLD.search(one["text"]) for one in papers)
    asked = " and ".join(filter(None, (", ".join(years[:-1]), years[-1])))
    what = "change its works" if old else "build"
    said = f"{paper['company']} asked in {asked} for permission to {what} at {paper['village']}"
    facts = {"kind": "application", "name": paper["company"], "since": int(years[0])}
    facts |= {"status": "there before" if old else "new"}
    return record(paper | facts, f"PARIVESH, {paper['number']}", said, _size(paper), quote=paper["text"])


def record(one: dict, source: str, *said: str, quote: str = "") -> Record:
    """What a tool gives back about one thing. A quote is the source's own words."""
    empty = {"places": "", "kind": "", "name": "", "since": None, "status": "", "km": None, "spot": None, "link": ""}
    kept = {key: one.get(key, value) for key, value in empty.items()}
    far = f"{kept['km']:g} km away" if kept["km"] is not None else ""
    line = ", ".join(filter(None, (*said, far)))
    what = f"{line}. {source}{': ' * bool(quote)}{quote}"
    says = _joined(*(one.get(key, "") for key in ("name", "operator", "title")))
    return {"what": what, "says": says, "quote": quote, "source": source} | kept
