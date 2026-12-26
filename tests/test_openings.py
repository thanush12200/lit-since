"""The places with a known year must keep the rules that tests/known/README.md promises."""

import json
import math
import re
from collections import Counter
from datetime import date
from itertools import combinations
from pathlib import Path
from urllib.parse import urlsplit

import pytest

KNOWN = Path(__file__).parent / "known"
QUIET = {"forest", "desert"}
YEARS = range(2014, 2025)

# South, north, west and east end of each state on OpenStreetMap, rounded outwards.
STATES = {
    "Andhra Pradesh": (12.6, 19.2, 76.7, 84.8),
    "Bihar": (24.2, 27.6, 83.3, 88.3),
    "Gujarat": (20.1, 24.8, 68.1, 74.5),
    "Karnataka": (11.5, 18.5, 74.0, 78.6),
    "Kerala": (8.2, 12.8, 74.8, 77.5),
    "Madhya Pradesh": (21.0, 26.9, 74.0, 82.9),
    "Odisha": (17.8, 22.6, 81.3, 87.5),
    "Rajasthan": (23.0, 30.2, 69.4, 78.3),
    "Tamil Nadu": (8.0, 13.6, 76.2, 80.4),
    "Uttarakhand": (28.7, 31.5, 77.5, 81.1),
    "West Bengal": (21.5, 27.3, 85.8, 89.9),
}


@pytest.fixture(scope="module")
def file():
    return json.loads((KNOWN / "openings.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def places(file):
    return file["places"]


@pytest.fixture(scope="module")
def openings(places):
    return [p for p in places if p["kind"] not in QUIET | {"town"}]


def km(a, b):
    north = (a["lat"] - b["lat"]) * 111.2
    east = (a["lon"] - b["lon"]) * 111.2 * math.cos(math.radians(a["lat"]))
    return math.hypot(north, east)


def months(text):
    year, month = text.split("-")
    return int(year) * 12 + int(month)


def test_there_are_enough_places_and_each_has_a_light_of_its_own(places):
    assert 16 <= len(places) <= 20
    assert len({p["name"] for p in places}) == len(places)
    for a, b in combinations(places, 2):
        # The pipeline measures a square of nine by nine cells, about 4.4 km wide.
        assert km(a, b) > 4.5, f"{a['name']} and {b['name']} would be measured as one light"


def test_every_place_lies_in_its_state(places):
    for p in places:
        south, north, west, east = STATES[p["state"]]
        assert south < p["lat"] < north and west < p["lon"] < east, p["name"]


def test_every_place_has_two_sources_with_different_publishers(file, places):
    for p in places:
        assert len({s["publisher"] for s in p["sources"]}) >= 2, p["name"]
        assert len({urlsplit(s["url"]).hostname for s in p["sources"]}) >= 2, p["name"]
        for s in p["sources"]:
            assert s["url"].startswith("https://"), s["url"]
            assert 3 <= len(s["quote"].split()) <= 25, s["quote"]
            if s["date"] is not None:
                date.fromisoformat((s["date"] + "-01")[:10])
                assert s["date"] <= file["made"], s["url"]


def test_two_publishers_give_the_opening_and_one_the_start_of_the_work(openings):
    for p in openings:
        opened = [s for s in p["sources"] if "opened" in s["shows"]]
        assert len({s["publisher"] for s in opened}) >= 2, p["name"]
        assert any("building_began" in s["shows"] for s in p["sources"]), p["name"]
        for s in opened:
            assert s["date"][:7] >= p["opened"], f"{s['url']} is older than the opening it reports"


def test_the_work_took_at_most_30_months(openings):
    for p in openings:
        took = months(p["opened"]) - months(p["building_began"])
        assert 0 < took <= 30, f"{p['name']}: {took} months"


def test_openings_are_spread_over_years_and_kinds(openings):
    years = {int(p["opened"][:4]) for p in openings}
    assert years <= set(YEARS)
    assert len(years) > len(YEARS) / 2
    kinds = Counter(p["kind"] for p in openings)
    assert len(kinds) >= 5
    assert max(kinds.values()) <= len(openings) / 3


def test_openings_are_far_from_cities(openings):
    for p in openings:
        city = p["nearest_city"]
        assert 8 <= city["edge_km"] <= km(p, city), p["name"]


def test_quiet_places_have_no_year_and_old_towns_were_lit_before(places):
    quiet = [p for p in places if p["kind"] in QUIET]
    towns = [p for p in places if p["kind"] == "town"]
    assert 2 <= len(quiet) <= 3 and 2 <= len(towns) <= 3
    assert {p["opened"] for p in quiet} == {None}
    assert {p["opened"] for p in towns} == {"before 2012"}


def test_the_list_of_candidates_says_which_places_were_kept(places):
    text = (KNOWN / "candidates.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| ([QT]?\d+) \|.*\| ([^|]+) \|$", text, re.MULTILINE)
    assert {number for number, result in rows if result.startswith("kept")} == {p["candidate"] for p in places}


def test_the_readme_says_how_to_run_the_test():
    text = (KNOWN / "README.md").read_text(encoding="utf-8")
    assert "python -m pipeline.known check" in text
    assert "8 of 10" in text
