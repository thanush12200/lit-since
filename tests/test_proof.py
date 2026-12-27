"""The lights, their names and their sources in these tests are invented."""

import json

import pytest

from pipeline import proof
from pipeline.proof import named, problems

LIGHT = {"id": 100_007, "lat": 20.0, "lon": 80.0, "light": 9.5, "before": 0.4, "state": "Odisha", "town": "Town", "km": 30}
# The light of each year from 2012 on, as in years.json. It passed the half in 2018
GREW = [0.4] * 6 + [6.0] + [9.5] * 8
YEAR = {"id": 100_007, "light": GREW, "since": 2018, "slowly": False, "came": None}


def source(publisher="The Paper", home="paper.example", **other):
    return {
        "publisher": publisher,
        "date": "2019-08-08",
        "url": f"https://www.{home}/news/1",
        "quote": "The first cars left the factory at Village on Thursday.",
        "shows": ["name", "building_began", "opened"],
    } | other


def answer(**other):
    return {
        "id": 100_007,
        "name": "Bharat car factory",
        "kind": "factory",
        "answer": "A car factory",
        "land": "fields",
        "about": "Cars are built here. The first one left the factory in August 2019.",
        "lat": 20.01,
        "lon": 80.01,
        "map": "https://www.openstreetmap.org/way/1",
        "building_began": "2017-10",
        "opened": "2019-08",
        "sources": [source(), source("The Ministry", "ministry.example")],
        "order": 1,
    } | other


@pytest.fixture(autouse=True)
def open_land(monkeypatch):
    monkeypatch.setattr(proof, "closed", lambda lat, lon: None)


def said(year=YEAR, light=LIGHT, **other):
    return problems(answer(**other), light, year)


def test_a_light_with_good_sources_and_a_fitting_year_is_proven():
    assert said() == []


# --- the sources ---


@pytest.mark.parametrize(
    "sources",
    [
        [],
        [source()],
        [source(), source("the paper", "other.example")],  # the same paper twice
        [source(), source("The Paper Online", "news.paper.example")],  # and here too
        [source(), source("Wikipedia", "en.wikipedia.org")],
        [source(), source("Global Energy Monitor", "gem.wiki")],
    ],
    ids=["none", "one", "same name", "same house", "Wikipedia", "GEM"],
)
def test_two_publishers_are_needed(sources):
    assert said(sources=sources) == ["fewer than two sources from different publishers"]


def test_a_kept_copy_belongs_to_the_publisher_of_the_page():
    kept = "https://web.archive.org/web/20200101000000/https://www.{}/news/1"
    one, other = kept.format("paper.example"), kept.format("ministry.example")
    assert said(sources=[source(url=one), source("The Ministry", url=other)]) == []
    assert said(sources=[source(url=one), source("The Paper Online")]) != []


@pytest.mark.parametrize(
    "broken",
    [
        {"url": "www.paper.example/news/1"},
        {"url": "https://paper/news"},
        {"url": "https://www.paper.example/news 1"},
        {"quote": ""},
        {"quote": "Two  spaces."},
        {"quote": "A line\nand another."},
        {"quote": "<b>Bold</b> words."},
        {"quote": "Long. " * 60},
        {"quote": "2019"},
        {"quote": "\u2026"},
        {"date": "8 August 2019"},
        {"date": "2019-13"},
        {"date": "2019-02-29"},
        {"publisher": ""},
    ],
    ids=str,
)
def test_a_source_has_a_publisher_a_date_a_link_and_a_quote(broken):
    good = [source("The Ministry", "ministry.example"), source("Daily", "daily.example")]
    [problem] = said(sources=[source(**broken), *good])
    assert problem.startswith("source 1: ")


@pytest.mark.parametrize("date", ["2019-08-08", "2019-08", "2019", None])
def test_a_page_may_have_no_exact_date(date):
    assert said(sources=[source(date=date), source("The Ministry", "ministry.example")]) == []


def test_the_name_and_both_dates_are_shown_by_a_source():
    silent = [source(shows=["opened"]), source("The Ministry", "ministry.example", shows=[])]
    assert said(sources=silent) == ["no source shows the name", "no source shows when the building began"]
    assert said(sources=silent, building_began=None) == ["no source shows the name"]


def test_what_only_wikipedia_says_is_not_shown():
    """Anybody can write there."""
    sources = [source(shows=["name"]), source("The Ministry", "ministry.example", shows=["building_began"])]
    wikipedia = source("Wikipedia", "en.wikipedia.org", shows=["opened"])
    assert said(sources=[*sources, wikipedia]) == ["no source shows when it opened"]


# --- the place ---


def test_the_light_is_in_the_list_of_lights():
    assert said(light=None) == ["there is no such light"]


def test_the_site_is_beside_the_light():
    assert said(lat=20.044, lon=80.0) == []
    assert said(lat=20.046, lon=80.0) == ["the site is 5.1 km away from the light"]


@pytest.mark.parametrize("where", [20.0, 20.01], ids=["light", "site"])
def test_nothing_on_closed_land_is_named_and_the_reason_is_not_told(monkeypatch, where):
    monkeypatch.setattr(proof, "closed", lambda lat, lon: "military land" if lat == where else None)
    assert said() == ["it is on closed land"]


@pytest.mark.parametrize("field", ["name", "answer", "about"])
def test_some_things_are_never_named_wherever_they_are(field):
    assert said(**{field: "A naval something"}) == ["it is on closed land"]


# --- the year ---


@pytest.mark.parametrize("since", [2016, 2017, 2018, 2019, 2020])
def test_a_light_comes_up_to_three_years_before_the_opening_and_one_after_it(since):
    assert said(YEAR | {"since": since}, building_began=None) == []


@pytest.mark.parametrize(
    ("since", "problem"),
    [
        (2015, "the light came in 2015, more than three years before the opening in 2019"),
        (2021, "the light came in 2021, more than one year after the opening in 2019"),
    ],
)
def test_another_light_was_there_before_or_came_later(since, problem):
    assert said(YEAR | {"since": since}, building_began=None) == [problem]


def test_nothing_shines_before_the_building_began():
    assert said(YEAR | {"since": 2016}) == ["the light came in 2016, before the building began in 2017"]
    assert said(YEAR | {"since": 2017}) == []


def test_without_an_opening_the_light_comes_in_the_first_years_of_the_building():
    assert said(YEAR | {"since": 2020}, opened=None) == []
    assert said(YEAR | {"since": 2021}, opened=None) == [
        "the light came in 2021, more than three years after the building began in 2017, and there is no opening"
    ]


def test_a_year_is_needed_to_ask_what_came_on():
    for year in (None, YEAR | {"since": None}, YEAR | {"since": "before 2012"}):
        assert said(year) == ["the pictures do not say when its light came"]
    assert said(building_began=None, opened=None) == ["nobody says when it was built or opened"]


@pytest.mark.parametrize("since", ["before 2012", None])
def test_where_there_was_a_little_light_before_the_year_counts_in_which_most_of_it_came(since):
    def with_most_in(came, **other):
        return said(YEAR | {"since": since, "came": came}, **other)

    for came in (2017, 2018, 2019, 2020, 2021):  # a place grows, so half of the light may come a year later than the first
        assert with_most_in(came) == []
    assert with_most_in(2022) == ["half of its light had come in 2022, more than two years after the opening in 2019"]
    assert with_most_in(2016) == ["half of its light had come in 2016, before the building began in 2017"]
    assert with_most_in(2015, building_began=None) == [
        "half of its light had come in 2015, more than three years before the opening in 2019"
    ]
    assert with_most_in(2021, opened=None) == []
    assert with_most_in(2022, opened=None) == [
        "half of its light had come in 2022, more than four years after the building began in 2017, and there is no opening"
    ]


def test_what_was_built_may_have_brought_the_first_light_or_most_of_it():
    first_a_village_and_then_a_factory = YEAR | {"since": 2014, "slowly": True, "came": 2018}
    assert said(first_a_village_and_then_a_factory) == []
    first_a_factory_and_then_more = YEAR | {"since": 2018, "came": 2025}
    assert said(first_a_factory_and_then_more) == []
    assert said(YEAR | {"since": 2014, "came": 2025}, building_began=None) == [
        "the light came in 2014, more than three years before the opening in 2019"
    ]


def test_a_place_does_not_open_before_the_building_began():
    assert said(building_began="2019-09") == ["it opened before the building began"]
    assert said(YEAR | {"since": 2019}, building_began="2019", opened="2019-02") == []


# --- the form ---


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", ""),
        ("name", "A name that is much too long for the small line above a picture"),
        ("kind", "thing"),
        ("answer", "Car factory"),
        ("answer", "A car factory."),
        ("land", "city"),
        ("about", ""),
        ("about", "Long. " * 60),
        ("map", "openstreetmap.org"),
        ("opened", "August 2019"),
        ("opened", 2019),
        ("work_seen", "December 2016"),
        ("work_seen", "2016-11-31"),
        ("lat", "20.0"),
        ("lat", float("nan")),
        ("sources", None),
    ],
)
def test_every_field_has_its_form(field, value):
    [problem] = said(**{field: value})
    assert problem.startswith(f"{field}: ")


def test_the_name_is_not_in_the_answer():
    """Every answer is a wrong one for other lights too, where the name would give it away."""
    assert said(answer="A Bharat car factory") == ["answer: the name is in it"]
    assert said(answer="The factory of Bharat") == ["answer: the name is in it"]
    assert said(name="The Airport of Town", answer="The airport", kind="airport") == []


def test_a_missing_field_is_reported_and_not_a_crash():
    one = answer()
    del one["land"]
    assert problems(one, LIGHT, YEAR) == ["land: it is missing"]


# --- all of them together ---


@pytest.fixture
def country(tmp_path, monkeypatch):
    monkeypatch.setenv("LIT_WORK", str(tmp_path))
    (tmp_path / "history").mkdir()
    lights = [LIGHT, LIGHT | {"id": 100_008, "lat": 21.0}]
    (tmp_path / "lights.json").write_text(json.dumps({"lights": lights}))
    (tmp_path / "history" / "years.json").write_text(json.dumps({"lights": [YEAR, YEAR | {"id": 100_008}]}))

    def ask(*answers):
        file = tmp_path / "answers.json"
        file.write_text(json.dumps({"lights": answers}))
        return named(file)

    return ask


def test_a_proven_answer_is_joined_with_the_facts_of_its_light(country):
    [one], wrong = country(answer())
    assert wrong == {}
    assert (one["name"], one["since"], one["slowly"], one["came"]) == ("Bharat car factory", 2018, False, 2018)
    assert (one["town"], one["km"]) == ("Town", 30)
    assert (one["lat"], one["lon"]) == (20.0, 80.0)  # the light, not the site


def test_a_light_beside_villages_can_be_proven(country, tmp_path):
    villages = YEAR | {"since": "before 2012", "light": [1.2] * 6 + [6.0] + [9.5] * 8}
    (tmp_path / "history" / "years.json").write_text(json.dumps({"lights": [villages]}))
    [one], wrong = country(answer())
    assert wrong == {}
    assert (one["since"], one["came"], one["light"]) == ("before 2012", 2018, 9.5)


def test_the_days_have_an_order_and_what_has_none_comes_last(country):
    third = answer(id=100_008, lat=21.0, order=None)
    assert [one["id"] for one in country(third, answer(order=2))[0]] == [100_007, 100_008]
    assert [one["id"] for one in country(third | {"order": 1}, answer(order=2))[0]] == [100_008, 100_007]


def test_what_is_not_proven_is_left_out_and_reported(country):
    good, wrong = country(answer(), answer(id=100_008, lat=21.0, sources=[source()]), answer(id=100_009))
    assert [one["id"] for one in good] == [100_007]
    assert wrong == {
        "100008 Bharat car factory": ["fewer than two sources from different publishers"],
        "100009 Bharat car factory": ["there is no such light"],
    }


def test_two_answers_for_one_light_are_both_left_out(country):
    good, wrong = country(answer(), answer(name="Another factory"))
    assert good == []
    assert [reasons for reasons in wrong.values()] == [["there are two answers for this light"]] * 2
