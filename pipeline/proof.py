"""Is it proven what stands at a light? The rules for answers/lights.json, which docs/data.md describes.

People find out what a light is and write down their sources. A program cannot say whether they are right,
but it can refuse what cannot be right: a site far away from its light, a factory that opened years before
or after the light came, a single source, or anything on closed land.
"""

import json
import re
from collections import Counter
from collections.abc import Iterator
from datetime import date
from math import isfinite
from pathlib import Path
from urllib.parse import urlsplit

from .near import distance
from .osm import closed, sensitive_name
from .paths import work
from .years import came

ANSWERS = Path(__file__).resolve().parents[1] / "answers" / "lights.json"

# The kinds of answers, and what the map calls such things. Some of them our list of the map does not have
KINDS = {
    "airport": ("airport",),
    "campus": ("university",),
    "cement works": ("cement works",),
    "dam": ("dam",),
    "factory": ("factory",),
    "farm": (),  # greenhouses and ponds, where they have lamps
    "hospital": (),
    "housing": (),
    "industrial area": ("industrial area",),
    "mine": ("mine", "quarry"),
    "offices": (),
    "oil and gas": ("oil and gas",),
    "port": ("harbour",),
    "power station": ("power station",),
    "railway": ("railway yard",),
    "refinery": ("refinery",),
    "resort": (),
    "road": ("toll plaza",),
    "solar park": ("solar park",),
    "stadium": ("stadium",),
    "steel works": ("steel works",),
    "substation": ("substation",),
    "temple": ("place of worship",),
    "town": (),
    "village": (),
    "warehouse": (),
    "water works": (),
    "wind park": ("wind park",),
}
LANDS = ("fields", "hill", "forest", "desert", "coast", "river", "town")

SOURCES = 2  # from different publishers
FEWEST = 4  # words of a quote
# They help to find sources, but anybody can write there
WEAK = ("wikipedia.org", "wikidata.org", "gem.wiki", "globalenergymonitor.org", "openstreetmap.org", "wikimapia.org")
KEPT = re.compile(r"https?://web\.archive\.org/web/\w+/(?=https?://)")  # a copy belongs to the publisher of the page

APART = 5  # km between a light and the middle of what stands there
EARLY, LATE = 3, 1  # years between the light and the opening: people build at night too
GROWS = 1  # A place grows, so half of its light may come a year later than the first of it
WORDS = ("no", "one", "two", "three", "four")

_DAY = re.compile(r"(19|20)\d\d(-(0[1-9]|1[0-2])(-(0[1-9]|[12]\d|3[01]))?)?")
_MONTH = re.compile(r"(19|20)\d\d(-(0[1-9]|1[0-2]))?")
_LINK = re.compile(r"https?://[\w-]+(\.[\w-]+)+(:\d+)?(/\S*)?")
_ANSWER = re.compile(r"(An?|The) \S[^.]{0,36}[^.\s]")


def _text(longest: int):
    return lambda value: (
        isinstance(value, str) and 0 < len(value) <= longest and value == " ".join(value.split()) and "<" not in value
    )


def _like(pattern: re.Pattern):
    return lambda value: isinstance(value, str) and pattern.fullmatch(value) is not None


def _or_nothing(fits):
    return lambda value: value is None or fits(value)


def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value)


def _day(value) -> bool:
    """A year, a month or a day, and not the 31st of November."""
    try:
        return _like(_DAY)(value) and bool(date.fromisoformat(f"{value}-01-01"[:10]))
    except ValueError:
        return False


def _quote(value) -> bool:
    """Fewer words are on many pages, whatever these are about."""
    return _text(300)(value) and len(value.split()) >= FEWEST


FORM = {
    "name": (_text(45), "up to 45 letters"),
    "kind": (lambda value: value in tuple(KINDS), f"one of {', '.join(KINDS)}"),
    "answer": (_like(_ANSWER), '"A", "An" or "The" and up to 40 letters, without a full stop'),
    "land": (lambda value: value in LANDS, f"one of {', '.join(LANDS)}"),
    "about": (_text(240), "one or two sentences, up to 240 letters"),
    "lat": (_number, "a number"),
    "lon": (_number, "a number"),
    "map": (_like(_LINK), "a link"),
    "building_began": (_or_nothing(_like(_MONTH)), "a year, a month like 2017-10, or null"),
    "opened": (_or_nothing(_like(_MONTH)), "a year, a month like 2019-08, or null"),
    "work_seen": (_or_nothing(_day), "a day like 2016-12-07, a month, a year, or null"),
    "sources": (lambda value: isinstance(value, list) and all(isinstance(one, dict) for one in value), "a list"),
    "order": (_or_nothing(_number), "a number or null"),
}
SOURCE = {
    "publisher": (_text(80), "a name"),
    "date": (_or_nothing(_day), "a day like 2019-08-08, a month, a year, or null"),
    "url": (_like(_LINK), "a link"),
    "quote": (_quote, "four words or more, up to 300 letters on one line, with single spaces"),
}
MAY_BE_MISSING = ("building_began", "opened", "work_seen", "order", "date")  # the same as null


def named(file: Path = ANSWERS) -> tuple[list[dict], dict[str, list[str]]]:
    """The proven answers, each with the facts of its light, in the order of the days, and what is wrong with the others."""
    answers = json.loads(file.read_text(encoding="utf-8"))["lights"]
    lights = _by_number(work() / "lights.json")
    years = _by_number(work() / "history" / "years.json")
    times = Counter(answer.get("id") for answer in answers)
    good, wrong = [], {}
    for answer in answers:
        number = answer.get("id")
        light, year = lights.get(number), years.get(number)
        if year:
            year |= {"came": came(year["light"])}
        found = ["there are two answers for this light"] if times[number] > 1 else problems(answer, light, year)
        if found:
            wrong[f"{number} {answer.get('name')}"] = found
        else:
            good.append(answer | light | {key: year[key] for key in ("since", "slowly", "came")})
    good.sort(key=lambda one: (one.get("order") is None, one.get("order") or 0, one["id"]))
    return good, wrong


def _by_number(file: Path) -> dict[int, dict]:
    return {one["id"]: one for one in json.loads(file.read_text())["lights"]}


def problems(answer: dict, light: dict | None, year: dict | None) -> list[str]:
    """Why this answer must not be shown. `light` is its entry in lights.json, `year` the one in years.json and `came`."""
    if found := [*_form(answer, FORM)] or [*_answer(answer)]:
        return found
    if light is None:
        return [*_sources(answer), "there is no such light"]
    return [*_sources(answer), *_place(answer, light), *out_of_time(answer, year)]


def _form(thing: dict, form: dict) -> Iterator[str]:
    for field, (fits, what) in form.items():
        if field not in thing and field not in MAY_BE_MISSING:
            yield f"{field}: it is missing"
        elif not fits(thing.get(field)):
            yield f"{field}: it should be {what}"


def _answer(answer: dict) -> Iterator[str]:
    """Every answer is a wrong one for other lights too, where the name would give it away."""
    names = {word for word in re.findall(r"\w+", answer["name"]) if word[0].isupper()}
    if not names.isdisjoint(re.findall(r"\w+", answer["answer"])[1:]):
        yield "answer: the name is in it"


def _sources(answer: dict) -> Iterator[str]:
    sources = answer["sources"]
    for number, source in enumerate(sources, 1):
        yield from (f"source {number}: {problem}" for problem in _form(source, SOURCE))
    strong = [one for one in sources if home(one) not in WEAK]
    names = {str(one.get("publisher")).casefold() for one in strong}
    if min(len(names), len({home(one) for one in strong})) < SOURCES:
        yield "fewer than two sources from different publishers"
        return
    shown = {what for source in strong for what in source.get("shows") or ()}
    if "name" not in shown:
        yield "no source shows the name"
    for field, when in (("building_began", "when the building began"), ("opened", "when it opened")):
        if answer.get(field) and field not in shown:
            yield f"no source shows {when}"


def home(source: dict) -> str:
    """Whose page it is: "business-standard.com" or "pib.gov.in", without the names before it."""
    host = urlsplit(KEPT.sub("", str(source.get("url")))).hostname or ""
    parts = host.removeprefix("www.").split(".")
    long = len(parts) > 2 and len(parts[-1]) == 2 and len(parts[-2]) <= 3  # co.in, gov.in, nic.in
    return ".".join(parts[-3:] if long else parts[-2:])


def _place(answer: dict, light: dict) -> Iterator[str]:
    if (km := distance(light, answer)) > APART:
        yield f"the site is {km:.1f} km away from the light"
    # Never say why: what this program prints may be read by anybody
    words = {"name": f"{answer['name']} {answer['answer']} {answer['about']}"}
    if closed(light["lat"], light["lon"]) or closed(answer["lat"], answer["lon"]) or sensitive_name(words):
        yield "it is on closed land"


def out_of_time(answer: dict, year: dict | None) -> Iterator[str]:
    """What was built must have brought the first light of a dark place, or most of the light of any place."""
    began, opened = answer.get("building_began"), answer.get("opened")
    lit = []
    if year and isinstance(year["since"], int):
        lit.append(_misfit("the light came", year["since"], 0, began, opened))
    if year and year["came"]:
        lit.append(_misfit("half of its light had come", year["came"], GROWS, began, opened))
    if began and opened and opened < began[: len(opened)]:
        yield "it opened before the building began"
    elif not lit:
        yield "the pictures do not say when its light came"
    elif not began and not opened:
        yield "nobody says when it was built or opened"
    elif all(lit):
        yield lit[0]


def _misfit(light: str, year: int, grows: int, began: str | None, opened: str | None) -> str | None:
    """Why something that was built and opened then cannot have brought a light of this year."""
    late, longest = LATE + grows, EARLY + grows
    if opened and year < int(opened[:4]) - EARLY:
        return f"{light} in {year}, more than {WORDS[EARLY]} years before the opening in {opened[:4]}"
    if opened and year > int(opened[:4]) + late:
        return f"{light} in {year}, more than {WORDS[late]} year{'s' * (late > 1)} after the opening in {opened[:4]}"
    if began and year < int(began[:4]):
        return f"{light} in {year}, before the building began in {began[:4]}"
    if began and not opened and year > int(began[:4]) + longest:
        since = f"more than {WORDS[longest]} years after the building began in {began[:4]}"
        return f"{light} in {year}, {since}, and there is no opening"
    return None
