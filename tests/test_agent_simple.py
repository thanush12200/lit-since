"""The two programs without any model that the agent has to beat."""

import pytest
from test_agent_atlas import KM, application, road, thing, village

from agent.simple import careful, nearest

LIGHT = {"id": 100007, "lat": 20.0, "lon": 80.0, "since": 2019, "slowly": False, "came": 2019}


def near(km, name="", **more):
    return thing(name=name, lat=20 + km * KM, source="OpenStreetMap", kind="factory") | more


def named(answer):
    return answer and (answer["name"], answer["kind"])


def test_nearest_takes_the_nearest_works_that_has_a_name(atlas):
    things = [near(0.1), near(2, "Far Works"), near(1, "Near Works"), near(0.5, "Small Temple", kind="place of worship")]
    assert named(nearest(atlas(things=things), LIGHT)) == ("Near Works", "factory")


def test_nearest_only_knows_the_map_and_does_not_look_farther_than_three_km(atlas):
    things = [near(1, "Listed Works", source="Global Energy Monitor"), near(3.1, "Far Works")]
    assert nearest(atlas(things=things), LIGHT) is None


@pytest.mark.parametrize(("kind", "said"), [("quarry", "mine"), ("power station", "power station"), ("airport", "airport")])
def test_an_answer_uses_the_words_of_answers(atlas, kind, said):
    assert nearest(atlas(things=[near(1, "Hill", kind=kind)]), LIGHT)["kind"] == said


def test_careful_knows_the_lists_too(atlas):
    listed = near(1, "Listed Works", source="Global Energy Monitor", kind="cement works")
    assert named(careful(atlas(things=[listed]), LIGHT)) == ("Listed Works", "cement works")


def test_careful_prefers_a_year_that_fits_to_a_shorter_way(atlas):
    things = [near(0.2, "Near Works"), near(0.1, "Old Works", since=1990), near(2, "New Works", since=2019)]
    assert named(careful(atlas(things=things), LIGHT)) == ("New Works", "factory")
    assert named(careful(atlas(things=things[:2]), LIGHT)) == ("Near Works", "factory")
    assert careful(atlas(things=things[1:2]), LIGHT) is None


def test_careful_prefers_what_often_shines_to_what_seldom_does(atlas):
    things = [near(0.1, "Hill Solar", kind="solar park"), near(1, "Hill Works"), near(0.2, "Hill Dam", kind="dam")]
    assert named(careful(atlas(things=things), LIGHT)) == ("Hill Works", "factory")
    assert named(careful(atlas(things=things[:1]), LIGHT)) == ("Hill Solar", "solar park")


def test_careful_prefers_the_nearer_one_of_a_kind_also_when_the_other_is_larger(atlas):
    things = [near(2, "Far Works", hectares=90), near(1, "Hill Works", hectares=9)]
    assert named(careful(atlas(things=things), LIGHT)) == ("Hill Works", "factory")


def test_a_year_says_nothing_about_a_light_that_was_always_there(atlas):
    things = [near(0, "Hill Refinery", kind="refinery"), near(1, "Hill Works", since=2019)]
    always = LIGHT | {"since": "before 2012", "came": None}
    assert named(careful(atlas(things=things), LIGHT)) == ("Hill Works", "factory")
    assert named(careful(atlas(things=things), always)) == ("Hill Refinery", "refinery")


def test_careful_takes_the_larger_one_of_two_that_are_both_around_the_light(atlas):
    def around(name, hectares):
        return near(0, name, hectares=hectares, box=[79.99, 19.99, 80.01, 20.01])

    assert named(careful(atlas(things=[around("Small Works", 10), around("Large Works", 90)]), LIGHT))[0] == "Large Works"


def test_careful_says_a_road_only_when_nothing_else_is_there(atlas):
    highway = road((20 + 0.2 * KM, 79.9), (20 + 0.2 * KM, 80.1), ref="NH 7", kind="national highway")
    assert named(careful(atlas(roads=[highway]), LIGHT)) == ("NH 7", "road")
    assert named(careful(atlas(roads=[highway], things=[near(1, "Hill Works")]), LIGHT)) == ("Hill Works", "factory")


def test_only_a_toll_plaza_right_beside_the_light_comes_first(atlas):
    works = near(2, "Hill Works")
    assert named(careful(atlas(things=[near(1, "Virul Toll Plaza", kind="toll plaza"), works]), LIGHT))[0] == "Hill Works"
    assert named(careful(atlas(things=[near(0.4, "Virul Toll Plaza", kind="toll plaza"), works]), LIGHT)) == (
        "Virul Toll Plaza",
        "road",
    )


def test_careful_names_a_toll_plaza_by_its_own_name_or_by_its_road(atlas):
    highway = road((20 + 0.2 * KM, 79.9), (20 + 0.2 * KM, 80.1), ref="NH 7", name="Hill Road", kind="national highway")
    booth = near(0.1, "Virul Toll Plaza", kind="toll plaza")
    assert named(careful(atlas(roads=[highway], things=[booth]), LIGHT)) == ("Virul Toll Plaza", "road")
    nameless = near(0.1, kind="toll plaza")
    assert named(careful(atlas(roads=[highway], things=[nameless, near(1, "Hill Works")]), LIGHT)) == (
        "NH 7 Hill Road",
        "road",
    )


def test_an_exit_of_an_expressway_is_lit_like_a_toll_plaza(atlas):
    way = road((20 + 0.3 * KM, 79.9), (20 + 0.3 * KM, 80.1), ref="ME 1", name="Hill Expressway", kind="expressway")
    way_out = road((20, 80), (20, 80), ref="12", name="Virul", kind="highway exit")
    rows = {"roads": [way, way_out], "things": [near(1, "Hill Works")]}
    assert named(careful(atlas(**rows), LIGHT)) == ("ME 1 Hill Expressway", "road")


def test_a_road_that_only_passes_by_is_not_the_answer(atlas):
    highway = road((20 + 0.8 * KM, 79.9), (20 + 0.8 * KM, 80.1), ref="NH 7", kind="national highway")
    assert careful(atlas(roads=[highway]), LIGHT) is None


def test_every_answer_brings_the_record_it_comes_from(atlas):
    answer = careful(atlas(things=[near(1, "Hill Works")]), LIGHT)
    assert answer["proof"]["what"] == 'factory "Hill Works", 1 km away. OpenStreetMap'


def test_careful_takes_the_company_that_asked_to_build_here_when_the_map_knows_no_works(atlas):
    here = {
        "villages": [village("Virul", 20 + 2 * KM, 80), village("Arvi", 20 + 18 * KM, 80)],
        "applications": [application("Expansion of the steel plant at Virul, Arvi", company="HILL STEEL LIMITED")],
        "roads": [road((20 + 0.2 * KM, 79.9), (20 + 0.2 * KM, 80.1), ref="NH 7", kind="national highway")],
    }
    assert named(careful(atlas(**here), LIGHT)) == ("HILL STEEL LIMITED", "factory")
    assert named(careful(atlas(**here, things=[near(1, "Hill Works")]), LIGHT)) == ("Hill Works", "factory")
    here["applications"] = [application("Steel plant at Virul, Arvi", company="HILL STEEL LIMITED")]
    assert named(careful(atlas(**here), LIGHT)) == ("NH 7", "road")  # they asked years after the light
    here["applications"] = [
        application("Expansion of the bypass at Virul, Arvi", company="NATIONAL HIGHWAYS AUTHORITY OF INDIA")
    ]
    assert named(careful(atlas(**here), LIGHT)) == ("NH 7", "road")
