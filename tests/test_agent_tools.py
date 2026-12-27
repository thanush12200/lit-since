"""What the tools say about an invented place at 20 N 80 E."""

import pytest
from test_agent_atlas import KM, application, road, thing, village

from agent.tools import applications, around, big_roads, villages_near


def says(records):
    return [record["what"] for record in records]


def test_every_thing_is_one_line_with_all_that_is_known(atlas):
    works = thing(
        lat=20 + 0.4 * KM,
        name="Hill Steel",
        operator="Hill Ltd",
        since=2019,
        status="operating",
        hectares=120.4,
        source="A list",
    )
    (record,) = around(atlas(things=[works]), 20, 80)
    assert record["what"] == 'steel works "Hill Steel" (Hill Ltd), operating since 2019, 120 hectares, 0.4 km away. A list'
    assert (record["kind"], record["name"], record["since"], record["km"]) == ("steel works", "Hill Steel", 2019, 0.4)
    assert record["says"] == "Hill Steel Hill Ltd"


@pytest.mark.parametrize(
    ("facts", "line"),
    [
        ({"name": ""}, "steel works without a name, 0 km away. map"),
        ({"since": 2019}, 'steel works "Hill Steel", since 2019, 0 km away. map'),
        (
            {"status": "construction", "since": 2027},
            'steel works "Hill Steel", under construction until 2027, 0 km away. map',
        ),
        ({"status": "construction"}, 'steel works "Hill Steel", under construction, 0 km away. map'),
        ({"status": "retired"}, 'steel works "Hill Steel", retired, 0 km away. map'),
        ({"operator": "Hill Steel"}, 'steel works "Hill Steel", 0 km away. map'),
        ({"hectares": 0.4}, 'steel works "Hill Steel", 0 km away. map'),
    ],
)
def test_what_is_not_known_is_not_said(atlas, facts, line):
    assert says(around(atlas(things=[thing(**facts)]), 20, 80)) == [line]


def test_when_there_is_too_much_the_things_without_a_name_go_first(atlas):
    nameless = [thing(name="", lat=20 + n * 0.1 * KM) for n in range(1, 11)]
    named = [thing(name=f"Works {n}", lat=20 + n * 0.2 * KM) for n in range(1, 11)]
    found = around(atlas(things=nameless + named), 20, 80, most=12)
    assert len(found) == 12
    assert sum(record["name"] != "" for record in found) == 10
    assert [record["km"] for record in found] == sorted(record["km"] for record in found)


def test_roads_say_their_number_and_their_name(atlas):
    def through(north, **more):
        return road((20 + north * KM, 79.9), (20 + north * KM, 80.1), **more)

    pieces = [
        through(0.2, name="Hill Road", ref="NH 7", kind="national highway"),
        through(0.4, ref="ME 1", kind="expressway", status="construction"),
        road((20 + 0.6 * KM, 80), (20 + 0.6 * KM, 80), name="Virul", ref="12", kind="highway exit"),
        through(1.4, ref="NH 8", kind="national highway"),
    ]
    assert says(big_roads(atlas(roads=pieces), 20, 80)) == [
        'national highway NH 7 "Hill Road", 0.2 km away. OpenStreetMap',
        "expressway ME 1, under construction, 0.4 km away. OpenStreetMap",
        'highway exit 12 "Virul", 0.6 km away. OpenStreetMap',
    ]


def test_one_hectare_is_not_1_hectares(atlas):
    things = [thing(hectares=size, name=f"{size}") for size in (0.6, 1.2, 1.6)]
    assert [one.split(", ")[1] for one in says(around(atlas(things=things), 20, 80))] == [
        "0 km away. map",
        "1 hectare",
        "2 hectares",
    ]


def test_what_the_atlas_knows_has_no_quote_and_needs_no_position(atlas):
    (record,) = around(atlas(things=[thing(operator="Hill Ltd")]), 20, 80)
    assert (record["quote"], record["places"], record["spot"]) == ("", "", None)


def test_villages_come_with_their_district(atlas):
    far = village("Nagpur", 20 + 6 * KM, 80)
    here = atlas(villages=[village("Virul", 20 + 2 * KM, 80), village("Arvi", 20 + 4 * KM, 80), far])
    assert says(villages_near(here, 20, 80)) == [
        'village "Virul" in Wardha, Maharashtra, 2 km away. GeoNames',
        'village "Arvi" in Wardha, Maharashtra, 4 km away. GeoNames',
    ]


AROUND_VIRUL = [
    village("Virul", 20 + 2 * KM, 80),
    village("Old Pul", 20 + 3 * KM, 80),
    village("Arvi", 20 + 18 * KM, 80),
    village("Faraway", 20 + 60 * KM, 80),
]


def found_by_villages(atlas, *papers):
    papers = [paper | {"company": paper["number"]} for paper in papers]
    found = applications(atlas(villages=AROUND_VIRUL, applications=papers), 20, 80)
    return [one["source"].removeprefix("PARIVESH, ") for one in found]


def test_an_application_belongs_here_when_it_names_a_village_nearby_and_its_town_or_district(atlas):
    papers = [
        application("Steel plant at village Virul, taluka Arvi", number="village and town", district="Other"),
        application("Steel plant at village Virul", number="only the village", district="Other"),
        application("Steel plant at village Virul", number="village and district", district="WARDHA"),
        application("Steel plant at Arvi", number="only the town"),
        application("Steel plant at Virul and Faraway", number="village and a far one", district="Other"),
        application("Steel plant at Virul and Arvipur", number="village and a longer name", district="Other"),
    ]
    assert set(found_by_villages(atlas, *papers)) == {"village and town", "village and district"}


def test_a_very_short_name_of_a_village_can_be_any_word_and_does_not_count(atlas):
    villages = [village("Pul", 20 + KM, 80), village("Arvi", 20 + 18 * KM, 80)]
    paper = application("Steel plant beside the pul, Arvi")
    assert applications(atlas(villages=villages, applications=[paper]), 20, 80) == []
    paper = application("Steel plant at Virul, beside the pul", district="Other")
    villages = [village("Virul", 20 + KM, 80), village("Pul", 20 + 9 * KM, 80)]
    assert applications(atlas(villages=villages, applications=[paper]), 20, 80) == []


def test_a_village_with_two_words_needs_both_side_by_side(atlas):
    papers = [
        application("Steel plant at Old Pul", number="right"),
        application("Steel plant beside the old bridge, called pul", number="wrong"),
    ]
    assert found_by_villages(atlas, *papers) == ["right"]


def test_the_application_that_names_most_places_around_comes_first_and_then_the_largest(atlas):
    papers = [
        application("Small steel plant at Virul", number="small", hectares=6.0),
        application("Large steel plant at Virul", number="large", hectares=60.0),
        application("Steel plant at Virul and Old Pul, Arvi", number="three", hectares=7.0),
    ]
    assert found_by_villages(atlas, *papers) == ["three", "large", "small"]


def test_who_asked_several_times_is_named_once_with_all_years(atlas):
    papers = [
        application("Steel plant at Virul, Arvi", number="A", date="2025-03-01", company="HILL STEEL PVT LTD"),
        application(
            "Steel plant at Virul, Old Pul, Arvi", number="B", date="2023-01-02", company="Hill Steel Private Limited"
        ),
        application("Steel plant at Virul, Arvi", number="C", date="2023-06-01", company="M/s. Hill Steel Pvt. Ltd."),
        application("Cement plant at Virul, Arvi", number="D", company="HILL CEMENT LIMITED"),
    ]
    found = says(applications(atlas(villages=AROUND_VIRUL, applications=papers), 20, 80))
    assert len(found) == 2
    assert found[0].startswith("Hill Steel Private Limited asked in 2023 and 2025 for permission to build at Virul")
    assert "PARIVESH, B: Steel plant at Virul, Old Pul, Arvi" in found[0]


@pytest.mark.parametrize("more", ["Expansion of the", "Modernisation of the", "Uprating of the", "EC for an operational"])
def test_who_wants_to_change_something_has_it_already(atlas, more):
    paper = application(f"{more} steel plant at Virul, Arvi", company="HILL STEEL LIMITED")
    (record,) = applications(atlas(villages=AROUND_VIRUL, applications=[paper]), 20, 80)
    assert record["what"].startswith(
        "HILL STEEL LIMITED asked in 2023 for permission to change its works at Virul, 40 hectares"
    )
    assert (record["since"], record["status"]) == (2023, "there before")


def test_one_paper_about_something_old_is_enough(atlas):
    papers = [
        application("Steel plant at Virul, Old Pul, Arvi", date="2022-03-01"),
        application("Expansion of the steel plant at Virul, Arvi", date="2024-03-01"),
    ]
    (record,) = applications(atlas(villages=AROUND_VIRUL, applications=papers), 20, 80)
    assert "asked in 2022 and 2024 for permission to change its works" in record["what"]
    assert (record["since"], record["status"]) == (2022, "there before")


def test_an_application_is_one_line_too(atlas):
    paper = application("Steel plant at Virul, Arvi", company="HILL STEEL LIMITED")
    (record,) = applications(atlas(villages=AROUND_VIRUL, applications=[paper]), 20, 80)
    assert record["what"] == (
        "HILL STEEL LIMITED asked in 2023 for permission to build at Virul, 40 hectares, 2 km away. "
        "PARIVESH, SIA/MH/IND/1/2023: Steel plant at Virul, Arvi"
    )
    assert (record["km"], record["since"], record["status"]) == (2.0, 2023, "new")
    (record,) = applications(atlas(villages=AROUND_VIRUL, applications=[paper | {"hectares": 0}]), 20, 80)
    assert "to build at Virul, 2 km away" in record["what"]
    assert record["name"] == "HILL STEEL LIMITED"


def test_a_paper_is_called_by_its_company_and_its_title_and_knows_which_words_are_places(atlas):
    text = "Steel plant at Virul, Arvi. The Golden Moon Casino is far away."
    paper = application(text, title="Steel plant at Virul, Arvi", company="HILL STEEL LIMITED")
    (record,) = applications(atlas(villages=AROUND_VIRUL, applications=[paper]), 20, 80)
    assert record["says"] == "HILL STEEL LIMITED Steel plant at Virul, Arvi"
    assert record["quote"] == text
    assert set(record["places"].split()) == {"virul", "arvi", "wardha", "maharashtra"}


def test_a_village_whose_district_nobody_knows_does_not_fit_every_paper(atlas):
    alone = [village("Virul", 20 + 2 * KM, 80, district="")]
    papers = [application("Steel plant at Virul", district="Nagpur"), application("Steel plant at Virul", district="")]
    assert applications(atlas(villages=alone, applications=papers), 20, 80) == []


def test_near_the_border_of_two_states_the_papers_of_both_count(atlas):
    villages = [village("Virul", 20 + 2 * KM, 80), village("Kosar", 20 + 3 * KM, 80, "Balod", "Chhattisgarh")]
    papers = [
        application("Steel plant at Virul", company="HILL STEEL LIMITED"),
        application("Steel plant at Kosar", company="DALE STEEL LIMITED", district="Balod", state="Chhattisgarh"),
        application("Steel plant at Virul", company="FAR STEEL LIMITED", state="Gujarat"),
    ]
    found = applications(atlas(villages=villages, applications=papers), 20, 80)
    assert {one["name"] for one in found} == {"HILL STEEL LIMITED", "DALE STEEL LIMITED"}
