"""One file in which every tool looks things up: what stands where in India, roads, villages, and who asked to build what.

`build` writes it, and `Atlas` can only read it. Where the rows come from is in agent.sources.
"""

import re
import sqlite3
from collections.abc import Callable, Iterable
from contextlib import closing
from math import cos, hypot, radians
from pathlib import Path
from urllib.parse import quote

import numpy as np

KM = 111.2  # in a degree of latitude

TABLES = {
    "things": ("source", "kind", "name", "operator", "since", "status", "hectares", "link", "lat", "lon"),
    "roads": ("kind", "name", "ref", "status", "line"),
    "villages": ("name", "district", "state", "lat", "lon"),
}
APPLICATIONS = ("text", "company", "title", "number", "date", "hectares", "district", "state", "link")


def build(
    file: Path,
    things: Iterable[dict] = (),
    roads: Iterable[dict] = (),
    villages: Iterable[dict] = (),
    applications: Iterable[dict] = (),
    credits: dict[str, str] | None = None,
) -> None:
    """Write everything into a new file. An old one stays as it is until the new one is complete."""
    part = file.with_suffix(".part")
    part.unlink(missing_ok=True)
    with closing(sqlite3.connect(part)) as db, db:
        db.execute("CREATE TABLE credits (source, credit)")
        db.executemany("INSERT INTO credits VALUES (?, ?)", (credits or {}).items())
        _fill(db, "things", things, lambda one: one["box"])
        _fill(db, "roads", map(_with_line, roads), lambda one: (*np.min(one["points"], 0), *np.max(one["points"], 0)))
        _fill(db, "villages", villages, lambda one: (one["lon"], one["lat"]) * 2)
        searched, kept = APPLICATIONS[:2], APPLICATIONS[2:]
        columns = [*searched, *(f"{column} UNINDEXED" for column in kept)]
        db.execute(f"CREATE VIRTUAL TABLE applications USING fts5 ({', '.join(columns)}, tokenize = 'porter')")
        rows = (one | {"state": _plain(one["state"])} for one in applications)
        values = (tuple(row[column] for column in APPLICATIONS) for row in rows)
        db.executemany(f"INSERT INTO applications VALUES ({_marks(APPLICATIONS)})", values)
    part.replace(file)


def _fill(db: sqlite3.Connection, table: str, rows: Iterable[dict], box: Callable) -> None:
    columns = TABLES[table]
    db.execute(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY, {', '.join(columns)})")
    db.execute(f"CREATE VIRTUAL TABLE {table}_box USING rtree (id, west, east, south, north)")
    for number, row in enumerate(rows, 1):
        west, south, east, north = map(float, box(row))
        values = (number, *(row[column] for column in columns))
        db.execute(f"INSERT INTO {table} VALUES ({_marks(values)})", values)
        db.execute(f"INSERT INTO {table}_box VALUES (?, ?, ?, ?, ?)", (number, west, east, south, north))


def _marks(values: tuple) -> str:
    return ", ".join("?" * len(values))


def _with_line(road: dict) -> dict:
    return road | {"line": np.asarray(road["points"], "<f4").tobytes()}


def _plain(state: str) -> str:
    return " ".join(state.casefold().split())


class Atlas:
    """Finds what is near a place. Every answer is a list of dictionaries, and `km` is how far away it is."""

    def __init__(self, file: Path):
        # The tools run in threads of their own, and nobody can write
        self.db = sqlite3.connect(f"file:{quote(str(file))}?mode=ro", uri=True, check_same_thread=False)
        self.db.row_factory = sqlite3.Row

    def credits(self) -> dict[str, str]:
        """Whose data this is and how it may be used."""
        return dict(self.db.execute("SELECT source, credit FROM credits").fetchall())

    def size(self) -> dict[str, int]:
        tables = (*TABLES, "applications")
        return {table: self.db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] for table in tables}

    def things(self, lat: float, lon: float, km: float) -> list[dict]:
        """What stands there. It counts from the box around it, so that 0 km means "in it"."""
        return self._near("things", lat, lon, km, _to_box)

    def villages(self, lat: float, lon: float, km: float) -> list[dict]:
        return self._near("villages", lat, lon, km, _to_box)

    def roads(self, lat: float, lon: float, km: float) -> list[dict]:
        """The roads, each of them once, however many pieces it has on the map."""
        found = {}
        for piece in self._near("roads", lat, lon, km, _to_line):
            del piece["line"]
            found.setdefault((piece["kind"], piece["ref"], piece["name"], piece["status"]), piece)
        return list(found.values())

    def applications(self, words: Iterable[str], state: str, most: int) -> list[dict]:
        """Who asked for permission to build something in this state, with any of these words or names in the text.

        The best fit comes first. A name of two words has to be there as it is.
        """
        names = (" ".join(re.findall(r"\w+", word)) for word in words)
        wanted = " OR ".join(f'"{name}"' for name in names if name)
        if not wanted:
            return []
        question = "SELECT * FROM applications WHERE applications MATCH ? AND state = ? ORDER BY rank LIMIT ?"
        return [dict(row) for row in self.db.execute(question, (wanted, _plain(state), most))]

    def _near(self, table: str, lat: float, lon: float, km: float, away: Callable) -> list[dict]:
        up = km / KM
        right = up / cos(radians(lat))
        rows = self.db.execute(
            f"SELECT {table}.*, west, east, south, north FROM {table}_box JOIN {table} USING (id)"
            " WHERE west <= ? AND east >= ? AND south <= ? AND north >= ?",
            (lon + right, lon - right, lat + up, lat - up),
        )
        found = sorted(((away(row, lat, lon), row) for row in rows), key=lambda one: (one[0], one[1]["name"], one[1]["id"]))
        columns = TABLES[table]
        return [{column: row[column] for column in columns} | {"km": round(far, 1)} for far, row in found if far <= km]


def _to_box(row: sqlite3.Row, lat: float, lon: float) -> float:
    right = max(row["west"] - lon, lon - row["east"], 0) * cos(radians(lat))
    up = max(row["south"] - lat, lat - row["north"], 0)
    return hypot(right, up) * KM


def _to_line(row: sqlite3.Row, lat: float, lon: float) -> float:
    steps = (np.frombuffer(row["line"], "<f4").reshape(-1, 2) - (lon, lat)) * (KM * cos(radians(lat)), KM)
    start, way = steps[:-1], np.diff(steps, axis=0)
    along = np.clip(-(start * way).sum(1) / np.maximum((way**2).sum(1), 1e-12), 0, 1)
    return float(np.hypot(*(start + way * along[:, None]).T).min())
