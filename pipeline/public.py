"""What may be on the website, and whether all of it is there. `python -m pipeline.publish` asks this.

The lists on the website name every file that a page can ask for. Each of them has to be there and to open, and
everything else is refused, above all lights far from any town that nobody has named yet: one of them could be a
place that must not be shown. Where work/lights.json is, these lights are looked for in every text.
"""

import json
import re
from collections.abc import Iterator
from datetime import date, timedelta
from itertools import pairwise
from os.path import relpath
from pathlib import Path

import numpy as np
from PIL import Image

from pipeline.known import FIRST as FIRST_KNOWN
from pipeline.near import Around
from pipeline.paths import work
from pipeline.spots import FIRST_FAR

LARGEST = 900_000_000  # bytes. GitHub Pages takes 1 GB
PHOTOGRAPHS = ("phone.jpg", "small.jpg", "mac.jpg", "last-night.json", "mornings.json")
RIVER = 48  # cells across
MIXED = 4  # weeks at both ends of a year, in which the packing mixes it with the next one
BLUR = 10  # grey steps. The packing makes equal weeks differ by up to 4.4. Real ones differ by 14.8 at least
BESIDE = 2  # km. The lights far from towns are at least three from each other, and more than four from every town

TEXT = (".html", ".css", ".js", ".json", ".svg", ".txt", ".xml", ".webmanifest")
PICTURES = (".webp", ".jpg", ".png")
FONT = ".woff2"
BLOCKED = "raw.githubusercontent.com"  # several networks in India do not open it
KEY = re.compile(r"\b(gh[opsu]_\w{30}|github_pat_\w{30}|AKIA\w{16}|AIza[\w-]{30}|(gsk_|sk-(\w+-)*)\w{20})|PRIVATE KEY-----")
LINK = re.compile(r"https?://[^\s\"'`<>]+")
NUMBER = re.compile(r"(?<![\w#.])\d{6}(?!\w|\.\d)")  # six digits that stand alone and are no colour

Files = dict[str, tuple[int, int] | None]  # names, and the size of the pictures


# --- the files that a page can ask for


def _map(folder: Path) -> Files:
    about = _json(folder / "map/map.json")
    files: Files = {"map/map.json": None}
    files |= {f"map/{one['file']}": (one["width"], 2 * one["height"]) for one in about["pictures"]}
    tiles = about["tiles"]
    names = {f"{row}-{column}" for row in range(tiles["rows"]) for column in range(tiles["columns"])} - {*tiles["empty"]}
    edge = tiles["size"] + 4
    return files | {f"map/{tiles['folder']}/{name}.webp": (edge, 2 * edge) for name in names}


def _names(folder: Path) -> Files:
    return {"places.json": None, "spellings.json": None}


def _river(folder: Path, light: int) -> Files:
    try:
        weeks = _json(folder / f"river/{light}.json")["weeks"]
    except (OSError, ValueError):  # this will be found when the file is opened
        weeks = 0
    return {f"river/{light}.json": None, f"river/{light}.webp": (RIVER, weeks)}


def _rivers(folder: Path) -> Files:
    files: Files = {}
    for number, light in enumerate(_json(folder / "places.json")["lights"]):
        files |= _river(folder, number) if light else {}
    return files


def _new_lights(folder: Path) -> Files:
    files: Files = {"new-lights.json": None}
    for light in _json(folder / "new-lights.json")["lights"]:
        day = [one for one in light["day"].values() if isinstance(one, dict)]  # the other value is how wide they are
        files |= _river(folder, light["id"]) | {picture["file"]: None for picture in day}
    return files


PARTS = {"map": _map, "names": _names, "rivers": _rivers, "new-lights": _new_lights}


def parts_of(folder: Path) -> list[str]:
    """All, but there may be no new lights yet."""
    return [part for part in PARTS if part != "new-lights" or (folder / "new-lights.json").exists()]


def _json(file: Path):
    return json.loads(file.read_text())


# --- the data


def check_data(folder: Path, parts: list[str] | None = None) -> list[str]:
    """What is wrong with the data of the website, or with some parts of it. Nothing, if the list is empty."""
    wanted: Files = {}
    for part in parts or parts_of(folder):
        try:
            wanted |= PARTS[part](folder)
        except (OSError, ValueError, LookupError, TypeError, AttributeError) as problem:
            return [f"the lists for the {part} cannot be read: {type(problem).__name__}: {problem}"]
    problems = [f"{name}: {what}" for name, size in sorted(wanted.items()) if (what := _broken(folder / name, size))]
    if parts is None:  # the photographs of last night come from their own branch
        there = {str(file.relative_to(folder)) for file in folder.rglob("*") if file.is_file()}
        strange = sorted(there - wanted.keys() - {f"wallpaper/{name}" for name in PHOTOGRAPHS})
        problems += [f"{name}: no page asks for this file, so it must not go online" for name in strange]
    return problems or [*_lists(folder, wanted), *_secrets(folder, folder, sorted(wanted))]


def _broken(file: Path, size: tuple[int, int] | None = None) -> str:
    """Why nobody could use this file."""
    if not file.is_file():
        return "is missing"
    if not file.stat().st_size:
        return "is empty"
    try:
        if file.suffix == ".json":
            _json(file)
        if file.suffix in PICTURES:
            with Image.open(file) as picture:
                picture.load()
                if size not in (None, picture.size):
                    return f"is {picture.width} x {picture.height} and not {size[0]} x {size[1]}"
    except (OSError, ValueError, SyntaxError) as problem:
        return f"does not open: {type(problem).__name__}"
    return ""


def _lists(folder: Path, wanted: Files) -> Iterator[str]:
    """Do the lists fit to each other, and does every light have a name?"""
    if "places.json" in wanted:
        places, spellings = _json(folder / "places.json"), _json(folder / "spellings.json")
        if places.get("provisional"):
            yield "places.json: it is provisional, so nobody keeps its numbers"
        if places["match"] != spellings["match"]:
            yield "places.json and spellings.json do not have the same match"
        many = sum(len(light) - 3 for light in places["lights"] if light)
        lists = {f"places.json: {field}": places[field] for field in ("state", "size", "from")}
        lists |= {f"spellings.json: {field}": spellings[field] for field in ("kannada", "hindi", "other")}
        lists |= {f"spellings.json: from.{field}": letters for field, letters in spellings["from"].items()}
        yield from (f"{name} has {len(one)} entries for {many} places" for name, one in lists.items() if len(one) != many)
        nameless = (number for number, light in enumerate(places["lights"]) if light and len(light) < 4)
        yield from (f"places.json: light {number} has no name" for number in nameless)
    if "new-lights.json" in wanted:
        for light in _json(folder / "new-lights.json")["lights"]:
            if not light.get("name"):
                yield f"new-lights.json: light {light['id']} has no name"
            if not FIRST_FAR <= light["id"] < FIRST_KNOWN:
                yield f"new-lights.json: {light['id']} is not the number of a light far from towns"
    near_border = _near_border()
    for name in wanted:
        if name.startswith("river/") and name.endswith(".json"):
            river = _json(folder / name)
            if f"river/{river['light']}.json" != name:
                yield f"{name}: it is the river of light {river['light']}"
            if len(river["seen"]) != river["weeks"]:
                yield f"{name}: seen has {len(river['seen'])} letters for {river['weeks']} weeks"
            elif river["yearly"] and not _once_a_year(river, folder / f"river/{river['light']}.webp"):
                yield f"{name}: it has to show one value a year, and its weeks differ"
            if river["light"] in near_border and not river["yearly"]:
                yield f"{name}: its town is near a border, and it shows every week"


def _near_border() -> set[int]:
    """The towns whose rivers may show only one value a year. Only the computers that make the data know them."""
    towns = work() / "towns.json"
    return {light["id"] for light in _json(towns)["lights"] if light["yearly"]} if towns.exists() else set()


def _once_a_year(river: dict, picture: Path) -> bool:
    """Whether all weeks of a year look the same, so that nobody can see when lights went out for some days."""
    first = date.fromisoformat(river["first"])
    years = np.array([(first + timedelta(days=river["step"] * week)).year for week in range(river["weeks"])])
    seen = np.array([*river["seen"]])
    with Image.open(picture) as opened:
        rows = np.asarray(opened.convert("L"), int)
    for year in np.unique(years):
        weeks = np.flatnonzero(years == year)
        inside = rows[weeks[MIXED:-MIXED]]
        if len(np.unique(seen[weeks])) > 1 or (len(inside) and np.ptp(inside, axis=0).mean() > BLUR):
            return False
    return True


# --- keys, and lights that nobody has named


def lights_far_from_towns() -> Path:
    """Only the computers that make the data have this file. It must never be on another one."""
    return work() / "lights.json"


def _secrets(data: Path, folder: Path, names: list[str]) -> Iterator[str]:
    """The files with a key, or with the number or the place of such a light. Others may read this, so no place is told."""
    new, secret = data / "new-lights.json", lights_far_from_towns()
    named = {light["id"] for light in _json(new)["lights"]} if new.exists() else set()
    lights = [light for light in _json(secret)["lights"] if light["id"] not in named] if secret.exists() else []
    unnamed, near = {light["id"] for light in lights}, Around(lights, lambda light: (light["lat"], light["lon"]))
    for name in names:
        if not name.endswith(TEXT):
            continue
        text = (folder / name).read_text(errors="replace")
        if KEY.search(text):
            yield f"{name}: has something in it that looks like a key"
        if name.endswith(".json"):
            numbers, places = _numbers_and_places(json.loads(text))
            numbers = {number for number in numbers if number >= FIRST_FAR} - named
        else:  # a program has other large numbers too
            numbers, places = unnamed.intersection(map(int, NUMBER.findall(LINK.sub("", text)))), _pairs(text)
        yield from (f"{name}: {one} is the number of a light that is not in new-lights.json" for one in sorted(numbers))
        if any(near(lat, lon, BESIDE) for lat, lon in places):
            yield f"{name}: it has the place of a light that nobody has named"


def _numbers_and_places(content) -> tuple[list[int], list[tuple[float, float]]]:
    """All numbers in a JSON file that may be those of lights, and all pairs that may be a latitude and a longitude."""
    numbers, places, rest = [], [], [content]
    while rest:
        one = rest.pop()
        if isinstance(one, dict):
            rest += [*one, *one.values()]
            one = [one.get("lat", one.get("latitude")), one.get("lon", one.get("longitude"))]
        elif isinstance(one, list):
            rest += one
        elif isinstance(one, int):
            numbers.append(one)
        elif isinstance(one, str):
            places += _pairs(one)
            if not re.search(r"\s|://", one):  # sentences and the addresses of others have numbers of their own
                numbers += map(int, NUMBER.findall(one))
        if isinstance(one, list) and len(one) > 1 and all(isinstance(number, int | float) for number in one[:2]):
            places += [(one[0], one[1]), (one[1], one[0])]
    return numbers, places


def _pairs(text: str) -> list[tuple[float, float]]:
    """Decimal numbers that stand beside each other in a text, in both orders."""
    found = list(re.finditer(r"(?<!\d)\d{1,3}\.\d{2,}", text))
    pairs = [(float(one[0]), float(other[0])) for one, other in pairwise(found) if other.start() - one.end() <= 12]
    return pairs + [(second, first) for first, second in pairs]


# --- the whole website


def check_website(folder: Path) -> list[str]:
    """What is wrong with the website as it was built, together with the photographs of last night."""
    problems = check_data(folder / "data")
    files = [file for file in folder.rglob("*") if file.is_file()]
    outside = {str(file.relative_to(folder)) for file in files if not file.is_relative_to(folder / "data")}
    for name in sorted(outside | {f"last-night/{name}" for name in PHOTOGRAPHS}):
        if not name.endswith((*TEXT, *PICTURES, FONT)):
            problems.append(f"{name}: the check does not know this kind of file, so it must not go online")
        elif what := _broken(folder / name):
            problems.append(f"{name}: {what}")
    pages = sorted(name for name in outside if name.endswith(TEXT))
    for name in pages:
        text = (folder / name).read_text(errors="replace")
        missing = [asked for asked in _asked(folder, name, text) if not asked.is_file()]
        problems += [f"{name}: asks for {relpath(asked, folder)}, which is missing" for asked in missing]
        if BLOCKED in text:
            problems.append(f"{name}: loads from {BLOCKED}, which several networks in India do not open")
    if (size := sum(file.stat().st_size for file in files)) > LARGEST:
        problems.append(f"the website has {size / 1e6:.0f} MB, and {LARGEST / 1e6:.0f} MB is the most")
    return problems or list(_secrets(folder / "data", folder, pages))


def _asked(folder: Path, name: str, text: str) -> Iterator[Path]:
    """The files of the website that a page, its style or its program names. In a program these are the names that
    Vite has made, with eight signs at the end: the addresses of the data are put together while it runs."""
    links = {
        ".html": r'\b(?:src|href|srcset)="([^"]+)"',
        ".css": r"""url\(["']?([^"')]+)""",
        ".js": r"""["'`]([\w./-]+-[\w-]{8}\.\w+)["'`]""",
    }
    for value in re.findall(links.get(Path(name).suffix, "(?!)"), text):
        for one in re.split(r",\s+", value):  # a srcset has several, each with its size
            link = re.split(r"[?#\s]", one)[0]
            if link and not re.match(r"\w+:|//", link):
                file = (folder / name).parent / link
                yield file / "index.html" if file.is_dir() else file
