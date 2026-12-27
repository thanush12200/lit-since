"""The lights and their names in these tests are invented."""

import json
from collections import Counter
from itertools import islice
from math import cos, radians

import pytest

from pipeline import answers, proof
from pipeline.answers import main, question, questions
from pipeline.pictures import NoAnswer

FACTS = {
    "light": 9.5,
    "before": 0.4,
    "state": "Odisha",
    "town": "Town",
    "km": 30,
    "near": [],
    "since": 2018,
    "slowly": False,
}


def light(number, kind, answer, land="fields", lat=20.0, lon=80.0):
    return FACTS | {"id": number, "kind": kind, "answer": answer, "land": land, "lat": lat, "lon": lon}


FACTORY = light(1, "factory", "A car factory")
OTHERS = [
    light(2, "factory", "A tyre factory", lat=21),
    light(3, "airport", "An airport", lat=22),
    light(4, "steel works", "A steel works", lat=23),
    light(5, "temple", "A temple town", lat=19),
    light(6, "port", "A port", "coast", lat=18),
    light(7, "industrial area", "An industrial park", lat=17),
    light(8, "village", "A village that got electricity", lat=16),
    light(9, "campus", "A university", lat=24),
    light(10, "mine", "A coal mine", "forest", lat=23.5),
    light(11, "power station", "A power station", lat=24.5),
]
EVERYBODY = [FACTORY, *OTHERS]


def wrong(asked, everybody=EVERYBODY, beside=()):
    choices, right = question(asked, everybody, set(beside))
    assert choices[right] == asked["answer"]
    assert len(choices) == len(set(choices)) == 4
    return set(choices) - {asked["answer"]}


# --- the wrong answers ---


def test_the_wrong_answers_are_right_ones_of_other_lights():
    assert wrong(FACTORY) <= {other["answer"] for other in OTHERS}


def test_no_wrong_answer_is_of_the_same_kind():
    assert "A tyre factory" not in wrong(FACTORY)
    everybody = [
        FACTORY,
        *OTHERS,
        light(12, "temple", "A temple", lat=22),
        light(13, "temple", "A temple on a hill", lat=22),
    ]
    assert sum("temple" in answer for answer in wrong(FACTORY, everybody)) <= 1


def test_the_same_words_are_never_offered_twice():
    """One light is called a factory and another one steel works, and both are "A steel plant"."""
    plant = light(20, "steel works", "A steel plant", lat=20.5)
    few = [plant, light(21, "factory", "A Steel plant", lat=21), OTHERS[1], OTHERS[3], OTHERS[7]]
    assert wrong(plant, few) == {"An airport", "A temple town", "A university"}
    assert question(plant, few[:-1], set()) is None
    twice = [FACTORY, OTHERS[1], light(22, "campus", "A temple town", lat=22), OTHERS[3], OTHERS[8]]
    assert wrong(FACTORY, twice) == {"An airport", "A temple town", "A coal mine"}


def test_what_the_map_has_beside_a_light_is_no_wrong_answer():
    few = [FACTORY, OTHERS[1], OTHERS[2], OTHERS[3], OTHERS[8]]  # airport, steel works, temple, coal mine
    assert wrong(FACTORY, few, beside=["airport"]) == {"A steel works", "A temple town", "A coal mine"}
    # The map has other words for some things
    assert wrong(FACTORY, few, beside=["quarry"]) == {"A steel works", "A temple town", "An airport"}


def test_what_stands_at_another_light_nearby_is_no_wrong_answer():
    few = [FACTORY, OTHERS[1], OTHERS[2], OTHERS[3], OTHERS[8]]
    assert "An airport" not in wrong(FACTORY, [*few, light(12, "airport", "An airport", lat=20.08)])


def test_what_large_works_often_have_is_no_wrong_answer_for_them():
    """A car factory in an industrial park is both, and many works have a power station of their own."""
    few = [FACTORY, OTHERS[1], OTHERS[2], OTHERS[3], OTHERS[5], OTHERS[9]]  # airport, steel, temple, park, power station
    assert wrong(FACTORY, few) == {"An airport", "A steel works", "A temple town"}


def test_a_village_is_never_a_wrong_answer_because_there_is_one_everywhere():
    few = [FACTORY, OTHERS[1], OTHERS[2], OTHERS[6]]
    assert question(FACTORY, few, set()) is None


def test_a_port_is_offered_at_the_coast_and_not_between_fields():
    coast = light(20, "temple", "A temple by the sea", "coast", lat=18.5)
    assert "A port" in wrong(coast)
    assert "A port" not in wrong(FACTORY)
    # but it is better than no question at all
    few = [FACTORY, OTHERS[1], OTHERS[3], OTHERS[4]]
    assert wrong(FACTORY, few) == {"An airport", "A temple town", "A port"}


def test_answers_from_the_same_land_come_first():
    near = [light(30 + n, kind, f"A {kind}", lat=20 + n) for n, kind in enumerate(("airport", "stadium", "dam"), 1)]
    far = [light(40 + n, kind, f"A far {kind}", "desert", lat=30) for n, kind in enumerate(("campus", "temple", "road"))]
    hill = light(1, "factory", "A car factory", "fields")
    assert wrong(hill, [hill, *far, near[0], near[1], light(33, "campus", "A college", lat=21)]) == {
        "A airport",
        "A stadium",
        "A college",
    }


def test_the_wrong_answers_take_turns():
    """Whoever comes every day would soon know the one that is offered all the time and never right."""
    roads = [light(n, "road", f"Road {n}", lat=10 + n) for n in range(6)]
    kinds = ("airport", "campus", "factory", "mine", "stadium", "temple")
    others = [light(10 + n, kind, f"A {kind}", lat=20 + n) for n, kind in enumerate(kinds)]
    asked = [four for one, four in questions(roads + others, []) if one["kind"] == "road"]
    offered = Counter(answer for choices, right in asked for answer in choices if answer != choices[right])
    assert offered == {f"A {kind}": 3 for kind in kinds}


def test_what_was_right_yesterday_is_not_offered_today():
    kinds = ("temple", "road", "airport", "campus", "factory", "mine", "stadium", "steel works")
    for number in range(0, 200, 10):
        lights = [light(number + n, kind, f"A {kind}", lat=10 + n) for n, kind in enumerate(kinds)]
        _, (today, (choices, right)) = islice(questions(lights, []), 2)
        assert choices[right] == today["answer"] == "A road"
        assert "A temple" not in choices


def test_a_light_always_has_the_same_question():
    first = question(FACTORY, EVERYBODY, set())
    assert question(FACTORY, EVERYBODY[::-1], set()) == first
    assert question(FACTORY, [*EVERYBODY, light(99, "village", "Another village", lat=21)], set()) == first


def test_the_right_answer_is_not_always_at_the_same_place():
    places = [question(FACTORY | {"id": number}, OTHERS, set())[1] for number in range(400)]
    assert all(75 <= places.count(place) <= 125 for place in range(4))


# --- the file for the website ---


def source(home):
    return {
        "publisher": home,
        "date": "2019",
        "url": f"https://{home}.example/1",
        "quote": "It opened in 2019.",
        "shows": ["name", "opened"],
    }


def answer(number, kind="factory", words="A car factory", **other):
    return {
        "id": number,
        "name": f"Works {number}",
        "kind": kind,
        "answer": words,
        "land": "fields",
        "about": "They opened in 2019.",
        "lat": 20.0 + number / 100_000,
        "lon": 80.0,
        "map": "https://www.openstreetmap.org/way/1",
        "building_began": None,
        "opened": "2019",
        "sources": [source("paper"), source("ministry")],
        "order": number,
    } | other


FOUR = [
    answer(100_001),
    answer(120_002, "airport", "An airport"),
    answer(140_003, "temple", "A temple"),
    answer(160_004, "campus", "A university"),
]


@pytest.fixture
def country(tmp_path, monkeypatch):
    """Four lights with their rivers, and a map with nothing on it."""
    work, site = tmp_path / "work", tmp_path / "site"
    monkeypatch.setenv("LIT_WORK", str(work))
    monkeypatch.setenv("LIT_SITE", str(site))
    monkeypatch.setattr(proof, "closed", lambda lat, lon: None)
    for folder in ("history", "osm", "river"):
        (work / folder).mkdir(parents=True)
    lights = [FACTS | {"id": one["id"], "lat": one["lat"], "lon": one["lon"]} for one in FOUR]
    (work / "lights.json").write_text(json.dumps({"lights": lights}))
    years = [{"id": one["id"], "light": [0.4] * 6 + [6.0] + [9.5] * 8, "since": 2018, "slowly": False} for one in FOUR]
    (work / "history" / "years.json").write_text(json.dumps({"lights": years}))
    (work / "osm" / "sites.json").write_text(json.dumps({"sites": []}))
    for one in FOUR:
        for ending in ("webp", "json"):
            (work / "river" / f"{one['id']}.{ending}").write_text(f"river of {one['id']}")

    def pictures(light):
        day = {"across": 5.0, "after": {"file": f"daylight/{light['id']}-after.webp", "date": "2026-11-20"}}
        return day if light["id"] == 100_001 else day | {"before": {"file": "…", "date": "2016-01-10"}}

    monkeypatch.setattr(answers, "publish", pictures)
    return tmp_path


def make(folder, *lights, steps=()):
    file = folder / "answers.json"
    file.write_text(json.dumps({"lights": lights}))
    code = main([*steps, "--answers", str(file)])
    made = folder / "site" / "new-lights.json"
    return code, json.loads(made.read_text()) if made.exists() else None


def test_the_file_has_what_the_website_needs(country):
    code, made = make(country, *FOUR)
    assert code == 0
    assert made["credit"] == "Daytime pictures: contains modified Copernicus Sentinel data 2016, 2026"
    first = made["lights"][0]
    assert set(first) == {
        *("id", "lat", "lon", "light", "before", "state", "town", "km", "since", "slowly", "came", "land", "name"),
        *("choices", "answer", "about", "map", "sources", "day"),
    }
    assert first["choices"][first["answer"]] == "A car factory"
    assert first["since"] == first["came"] == 2018 and first["before"] == 0.4
    assert first["sources"][0] == {
        "publisher": "paper",
        "date": "2019",
        "url": "https://paper.example/1",
        "quote": "It opened in 2019.",
    }
    assert "before" not in first["day"] and "before" in made["lights"][1]["day"]


def test_a_source_without_a_date_has_an_empty_text(country):
    _, made = make(country, answer(100_001, sources=[source("paper") | {"date": None}, source("ministry")]), *FOUR[1:])
    assert [one["date"] for one in made["lights"][0]["sources"]] == ["", "2019"]


@pytest.mark.parametrize("way", ["west", "east", "south", "north"])
def test_what_the_map_has_within_five_km_is_not_offered(country, way):
    """There are four kinds of lights, so without the airport there is no question about the first one."""
    lat, lon = FOUR[0]["lat"], FOUR[0]["lon"]
    side, up = 1 / (111.2 * cos(radians(lat))), 1 / 111.2  # degrees in a km

    def asked(km):
        """The airport is 3 km long, and its nearest edge is so far away from the light."""
        near, far = (km, km + 3) if way in ("east", "north") else (-km - 3, -km)
        across = way in ("west", "east")
        box = [near * side, -up, far * side, up] if across else [-side, near * up, side, far * up]
        site = {"kind": "airport", "box": [lon + box[0], lat + box[1], lon + box[2], lat + box[3]]}
        (country / "work" / "osm" / "sites.json").write_text(json.dumps({"sites": [site]}))
        return [one["id"] for one in make(country, *FOUR)[1]["lights"]]

    assert 100_001 in asked(5.1)
    assert 100_001 not in asked(4.9)


def test_the_rivers_of_named_lights_go_to_the_website_and_no_others(country):
    (country / "work" / "river" / "100009.webp").write_text("nobody knows what this is")
    make(country, *FOUR)
    shown = {path.name for path in (country / "site" / "river").iterdir()}
    assert shown == {f"{one['id']}.{ending}" for one in FOUR for ending in ("webp", "json")}


def test_what_is_no_longer_named_disappears_from_the_website(country):
    make(country, *FOUR)
    river, pictures = country / "site" / "river", country / "site" / "daylight"
    pictures.mkdir()
    (river / "236.webp").write_text("the river of a town")
    (river / ".DS_Store").write_text("from the Finder")
    for number in (100_001, 120_002):
        (pictures / f"{number}-after.webp").write_text("")
    code, made = make(country, answer(100_001, sources=[]), *FOUR[1:])
    assert code == 1
    assert [one["id"] for one in made["lights"]] == []  # three are too few for a question with four answers
    assert {path.name for path in river.iterdir()} == {"236.webp", ".DS_Store"}
    assert list(pictures.iterdir()) == []


def test_a_light_without_a_river_or_a_clear_picture_is_left_out_and_reported(country, monkeypatch, capsys):
    (country / "work" / "river" / "100001.webp").unlink()
    monkeypatch.setattr(answers, "publish", lambda light: {"across": 5.0})
    assert make(country, *FOUR)[0] == 1
    said = capsys.readouterr().out
    assert "100001 Works 100001: it has no river" in said
    assert "120002 Works 120002: there is no clear daytime picture that may be shown" in said


def test_four_answers_are_needed_for_a_question(country, capsys):
    code, made = make(country, *FOUR[1:])
    assert code == 1 and made["lights"] == []
    assert "120002 Works 120002: there are not three wrong answers for it" in capsys.readouterr().out


def test_a_busy_server_costs_one_light_and_not_the_file(country, monkeypatch, capsys):
    def busy(light):
        raise NoAnswer("Planetary Computer: the server answered 503")

    monkeypatch.setattr(answers, "publish", busy)
    code, _ = make(country, *FOUR)
    assert code == 1
    assert "160004 Works 160004: Planetary Computer: the server answered 503" in capsys.readouterr().out


def test_check_writes_nothing(country, capsys):
    code, made = make(country, *FOUR, steps=["check"])
    assert code == 0 and made is None
    code, made = make(country, *FOUR[1:], answer(100_001, sources=[]), steps=["check"])
    assert code == 1 and made is None
    said = capsys.readouterr().out
    assert "100001 Works 100001: fewer than two sources from different publishers" in said
    assert "3 of 4 answers are proven" in said


def test_check_with_pages_looks_for_the_quotes_of_all_proven_answers(country, monkeypatch, capsys):
    asked = []

    def pages(lights):
        asked.extend(one["id"] for one in lights)
        return {"120002 Works 120002": ["source 1: the page does not say this"]}

    monkeypatch.setattr(answers, "check", pages)
    assert make(country, *FOUR, steps=["check"])[0] == 0 and asked == []
    code, _ = make(country, answer(100_001, sources=[]), *FOUR[1:], steps=["check", "--pages"])
    assert code == 1 and asked == [120_002, 140_003, 160_004]
    said = capsys.readouterr().out
    assert "120002 Works 120002: source 1: the page does not say this" in said
    assert "2 of 4 answers are proven" in said
