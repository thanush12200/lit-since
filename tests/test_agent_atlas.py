"""The places in these tests are invented. 0.009 degrees are one kilometre."""

import sqlite3
from math import cos, radians

import pytest

from agent.atlas import Atlas, build

KM = 1 / 111.2


def thing(name="Hill Steel", lat=20.0, lon=80.0, **more):
    here = {"source": "map", "kind": "steel works", "name": name, "operator": "", "since": None, "status": "", "link": ""}
    return here | {"lat": lat, "lon": lon, "box": [lon, lat, lon, lat], "hectares": 0} | more


def road(*points, name="", ref="", kind="trunk road", status=""):
    return {"kind": kind, "name": name, "ref": ref, "status": status, "points": [[lon, lat] for lat, lon in points]}


def village(name, lat, lon, district="Wardha", state="Maharashtra"):
    return {"name": name, "lat": lat, "lon": lon, "district": district, "state": state}


def application(text, district="Wardha", state="Maharashtra", **more):
    here = {"number": "SIA/MH/IND/1/2023", "date": "2023-01-02", "company": "Hill Steel Ltd", "hectares": 40.0, "link": ""}
    return here | {"title": text, "text": text, "district": district, "state": state} | more


def test_the_nearest_thing_comes_first(atlas):
    far, near = thing("Far Works", lat=20 + 2 * KM), thing("Near Works", lat=20 + 1 * KM)
    found = atlas(things=[far, near]).things(20, 80, km=3)
    assert [(one["name"], one["km"]) for one in found] == [("Near Works", 1.0), ("Far Works", 2.0)]


def test_a_thing_counts_from_its_edge_and_is_0_km_away_when_we_stand_in_it(atlas):
    works = thing(lat=20.02, box=[79.99, 20.01, 80.01, 20.03])
    here = atlas(things=[works])
    assert here.things(20, 80, km=3)[0]["km"] == pytest.approx(0.01 / KM, abs=0.06)
    assert here.things(20.02, 80.005, km=3)[0]["km"] == 0


def test_what_is_too_far_away_is_not_found(atlas):
    here = atlas(things=[thing(lat=20 + 3.1 * KM)])
    assert here.things(20, 80, km=3) == []
    assert len(here.things(20, 80, km=3.2)) == 1


def test_a_corner_of_the_box_around_us_is_farther_than_its_side(atlas):
    assert atlas(things=[thing(lat=20 + 2.5 * KM, lon=80 + 2.5 * KM)]).things(20, 80, km=3) == []


def test_a_degree_to_the_east_is_shorter_than_one_to_the_north(atlas):
    east = 80 + 2.9 * KM / cos(radians(30))
    here = atlas(things=[thing(lat=30, lon=east)], villages=[village("Virul", 30, east)])
    assert [one["km"] for one in here.things(30, 80, 3)] == [2.9]
    assert [one["km"] for one in here.villages(30, 80, 3)] == [2.9]


def test_a_road_counts_from_its_nearest_point_and_not_from_a_corner(atlas):
    long = road((20 + 0.5 * KM, 79), (20 + 0.5 * KM, 81), name="Long Road", ref="NH 1")
    assert [(one["name"], one["ref"], one["km"]) for one in atlas(roads=[long]).roads(20, 80, km=1)] == [
        ("Long Road", "NH 1", 0.5)
    ]


def test_a_road_to_the_east_is_nearer_than_its_degrees_say(atlas):
    east = 80 + 0.9 * KM / cos(radians(30))
    assert [one["km"] for one in atlas(roads=[road((29.9, east), (30.1, east), ref="NH 1")]).roads(30, 80, km=1)] == [0.9]


def test_the_pieces_of_a_road_are_one_road(atlas):
    pieces = [road((20 + n * KM, 79.99), (20 + n * KM, 80.01), ref="NH 1") for n in (0.8, 0.3, 0.6)]
    other = road((20 + 0.9 * KM, 79.99), (20 + 0.9 * KM, 80.01), ref="NH 2")
    assert [(one["ref"], one["km"]) for one in atlas(roads=[*pieces, other]).roads(20, 80, km=1)] == [
        ("NH 1", 0.3),
        ("NH 2", 0.9),
    ]


def test_villages_say_in_which_district_they_are(atlas):
    here = atlas(villages=[village("Virul", 20 + 2 * KM, 80), village("Arvi", 20 + 30 * KM, 80)])
    assert here.villages(20, 80, km=5) == [
        {"name": "Virul", "lat": 20 + 2 * KM, "lon": 80, "district": "Wardha", "state": "Maharashtra", "km": 2.0}
    ]


def test_an_application_is_found_by_any_of_the_words_and_the_best_fit_comes_first(atlas):
    here = atlas(
        applications=[
            application("Stone quarry at Arvi", number="A"),
            application("Steel plant at village Virul, near Arvi", number="B"),
            application("Housing at Nagpur", number="C"),
        ]
    )
    assert [one["number"] for one in here.applications(["Virul", "Arvi"], state="Maharashtra", most=5)] == ["B", "A"]
    assert [one["number"] for one in here.applications(["Virul", "Arvi"], state="Maharashtra", most=1)] == ["B"]


def test_a_name_of_two_words_has_to_be_there_as_it_is(atlas):
    papers = [application("Steel plant at Old Pul", number="A"), application("Old steel plant at Pul", number="B")]
    here = atlas(applications=papers)
    assert [one["number"] for one in here.applications(["Old Pul"], state="Maharashtra", most=5)] == ["A"]


def test_an_application_from_another_state_is_not_found(atlas):
    here = atlas(applications=[application("Steel plant at Virul", state="ANDHRA PRADESH ")])
    assert here.applications(["Virul"], state="Maharashtra", most=5) == []
    assert here.applications(["Virul"], state="Andhra Pradesh", most=5)[0]["district"] == "Wardha"


@pytest.mark.parametrize("words", ['"', "Virul AND", "a* OR (", "NEAR(", "", "-", "Virul's"])
def test_no_words_can_break_the_search(atlas, words):
    here = atlas(applications=[application("Steel plant at Virul")])
    assert isinstance(here.applications([words], state="Maharashtra", most=5), list)


def test_nobody_can_change_the_atlas(atlas):
    here = atlas(things=[thing()])
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        here.db.execute("DELETE FROM things")


def test_a_broken_build_leaves_the_old_atlas_alone(atlas, tmp_path):
    atlas(things=[thing()])
    with pytest.raises(KeyError):
        build(tmp_path / "atlas.db", things=[{"name": "no place"}])
    assert len(Atlas(tmp_path / "atlas.db").things(20, 80, km=1)) == 1
