"""What Wikidata knows about places. Its data is free to use (CC0).

A place is found by its GeoNames number, or by its Wikidata number when OpenStreetMap gives one.
Answers are kept in files, so that everything is asked for only once: delete a file to ask again.
"""

import json
import time
from collections.abc import Iterable
from pathlib import Path

import requests

SERVICE = "https://query.wikidata.org/sparql"
AT_ONCE = 400  # numbers in one question. The service stops a question after a minute, this takes seconds

QUESTION = """SELECT ?item ?geonames ?what ?text ?lang WHERE {
  %s
  OPTIONAL { ?item wdt:P1566 ?geonames }
  { ?item rdfs:label ?text . BIND(LANG(?text) AS ?lang) FILTER(?lang IN ("en", "kn", "hi")) BIND("label" AS ?what) }
  UNION { ?item skos:altLabel ?text . FILTER(LANG(?text) = "en") BIND("other" AS ?what) }
  UNION { ?item wdt:P625 ?text . BIND("place" AS ?what) }
}"""
FIELDS = {"en": "english", "kn": "kannada", "hi": "hindi"}

# Classes of places that are never named. "Military base" is left out: in India it holds mostly old forts
SENSITIVE = {
    "Q695850": "military land",  # air base
    "Q1324633": "military land",  # naval base
    "Q18691599": "military land",  # military installation
    "Q57178953": "military land",  # cantonment
    "Q134447": "a nuclear site",  # nuclear power plant, also a planned one
    "Q80877": "a nuclear site",  # nuclear reactor
    "Q40357": "a prison",
}
CENSUS_TOWN = "Q16830604"  # the only one of these classes that never holds a temple or a sports ground
# City, town, town in India, census town, town panchayat, notified area
TOWNS = ("Q515", "Q3957", "Q58339518", CENSUS_TOWN, "Q7130304", "Q4464237")


def look_up(numbers: list[str], folder: Path, session=requests, wait: float = 3) -> dict[str, dict]:
    """What Wikidata knows about these numbers and all that were asked for before, by Wikidata number."""
    file = folder / "names.json"
    known = json.loads(file.read_text()) if file.exists() else {"asked": [], "items": {}}
    new = sorted(set(numbers) - set(known["asked"]) - set(known["items"]))
    for start in range(0, len(new), AT_ONCE):
        if start:
            time.sleep(wait)
        part = new[start : start + AT_ONCE]
        items = " ".join(f"wd:{number}" for number in part if number.startswith("Q"))
        others = " ".join(f'"{number}"' for number in part if not number.startswith("Q"))
        for choice in (
            f"VALUES ?item {{ {items} }}" if items else "",
            f"VALUES ?number {{ {others} }} ?item wdt:P1566 ?number ." if others else "",
        ):
            if choice:
                _add(known["items"], _ask(QUESTION % choice, session, wait))
        known["asked"] += part
        folder.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(known, ensure_ascii=False))
    return known["items"]


def sensitive(folder: Path, session=requests) -> list[dict]:
    """Where Wikidata has military, nuclear and prison sites in India."""
    rows = _of_kinds(SENSITIVE, "?item ?kind ?place", "", folder / "sensitive.json", session)
    return [{"why": SENSITIVE[_number(row["kind"])]} | _position(row["place"]) for row in rows]


def towns(folder: Path, session=requests) -> list[dict]:
    """What Wikidata calls a town in India, and whether it is a census town. The map often has only a village."""
    name = ' ; rdfs:label ?name . FILTER(LANG(?name) = "en")'
    found = {}
    for row in _of_kinds(TOWNS, "?item ?kind ?name ?place", name, folder / "towns.json", session):
        number = _number(row["item"])
        town = {"wikidata": number, "name": row["name"], "census": False} | _position(row["place"])
        found.setdefault(number, town)["census"] |= _number(row["kind"]) == CENSUS_TOWN
    return list(found.values())


def _of_kinds(kinds: Iterable[str], what: str, more: str, file: Path, session) -> list[dict]:
    """Everything in India that belongs to one of these classes and has a position."""
    if not file.exists():
        values = " ".join(f"wd:{kind}" for kind in kinds)
        where = f"VALUES ?kind {{ {values} }} ?item wdt:P31 ?kind ; wdt:P17 wd:Q668 ; wdt:P625 ?place{more}"
        rows = _ask(f"SELECT DISTINCT {what} WHERE {{ {where} }}", session)
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(rows, ensure_ascii=False))
    return [row for row in json.loads(file.read_text()) if row["place"].startswith("Point(")]


def _number(address: str) -> str:
    """Q1 from http://www.wikidata.org/entity/Q1"""
    return address.rsplit("/", 1)[-1]


def _position(text: str) -> dict[str, float]:
    """From "Point(76.4 15.27)", longitude first."""
    lon, lat = text.removeprefix("Point(").removesuffix(")").split()
    return {"lat": float(lat), "lon": float(lon)}


def _ask(question: str, session, wait: float = 3, tries: int = 4) -> list[dict]:
    headers = {
        "User-Agent": "lit-since/0.1 (night lights of towns; python-requests)",
        "Accept": "application/sparql-results+json",
    }
    for attempt in range(1, tries + 1):
        reply = session.post(SERVICE, data={"query": question}, headers=headers, timeout=90)
        if reply.status_code == 200 or attempt == tries:
            break
        time.sleep(max(wait * attempt * 5, float(reply.headers.get("Retry-After", 0) if wait else 0)))
    reply.raise_for_status()
    return [{key: found["value"] for key, found in row.items()} for row in reply.json()["results"]["bindings"]]


def _add(items: dict[str, dict], rows: list[dict]) -> None:
    for row in rows:
        item = items.setdefault(_number(row["item"]), {"geonames": [], "other": []})
        if "geonames" in row and row["geonames"] not in item["geonames"]:
            item["geonames"].append(row["geonames"])
        if row["what"] == "label":
            item[FIELDS[row["lang"]]] = row["text"]
        elif row["what"] == "other" and row["text"] not in item["other"]:
            item["other"].append(row["text"])
        elif row["what"] == "place" and "lat" not in item:
            item |= _position(row["text"])
