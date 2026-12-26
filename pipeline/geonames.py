"""Places of India with their number of people, from GeoNames (geonames.org, CC BY 4.0)."""

import io
import zipfile
from collections.abc import Iterator
from pathlib import Path

import requests

from .spelling import plain

SHELF = "https://download.geonames.org/export/dump/"
PLACES, NAMES = "IN.zip", "alternatenames/IN.zip"
GONE = ("PPLH", "PPLQ", "PPLW")  # historical, abandoned, destroyed
QUARTER = "PPLX"
ENGLISH = ("", "en")  # "" is a spelling without a language. Others are how Russian or Dutch writes a name


def places(folder: Path, session=requests) -> list[dict]:
    """Every inhabited place, also those without a number of people (0)."""
    found = {}
    for row in _rows(PLACES, folder, session):
        if row[6] == "P" and row[7] not in GONE:
            found[row[0]] = {
                "id": int(row[0]),
                "name": plain(row[2]) or plain(row[1]),
                "other": [],
                "lat": float(row[4]),
                "lon": float(row[5]),
                "people": int(row[14] or 0),
                "quarter": row[7] == QUARTER,
            }
    for row in _rows(NAMES, folder, session):
        place, name = found.get(row[1]), plain(row[3])
        if place and row[2] in ENGLISH and name and name not in (place["name"], *place["other"]):
            place["other"].append(name)
    return [place for place in found.values() if place["name"]]


def _rows(name: str, folder: Path, session) -> Iterator[list[str]]:
    """The table in one of the archives. It is downloaded once: delete the file to get a newer one."""
    kept = folder / name.replace("/", "-")
    if not kept.exists():
        reply = session.get(SHELF + name, timeout=120)
        reply.raise_for_status()
        folder.mkdir(parents=True, exist_ok=True)
        kept.write_bytes(reply.content)
    with zipfile.ZipFile(kept) as archive, io.TextIOWrapper(archive.open("IN.txt"), "utf-8", newline="\n") as table:
        for line in table:
            if line.strip():
                yield line.rstrip("\n").split("\t")
