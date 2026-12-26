"""The places in these tests are invented."""

from pipeline.join import join

KM = 1 / 111.2  # in degrees of latitude


def geo(number, name, lat, lon=80.0, people=20000, other=(), quarter=False):
    """A place as pipeline.geonames gives it."""
    return {
        "id": number,
        "name": name,
        "other": list(other),
        "lat": lat,
        "lon": lon,
        "people": people,
        "quarter": quarter,
    }


def mapped(number, name, lat, lon=80.0, kind="town", state="Karnataka", **more):
    """A place as pipeline.osm gives it."""
    return {"osm": f"n{number}", "kind": kind, "name": name, "lat": lat, "lon": lon, "state": state} | more


def names(places):
    return sorted(place.names.get("o") or place.names["g"] for place in places)


# --- one place from several sources ---


def test_two_sources_become_one_place():
    [place] = join(
        [geo(1, "Hosanagara", 20.0, people=50000, other=["Newpet"])],
        [mapped(7, "Hosanagar", 20.003), mapped(8, "Elsewhere", 21.0, kind="village")],
        {},
    )
    assert (place.id, place.people, place.kind, place.state) == (1, 50000, "town", "Karnataka")
    assert (place.lat, place.lon) == (20.003, 80.0)  # the map knows better where it is
    assert place.names == {"g": "Hosanagara", "o": "Hosanagar"}
    assert "Newpet" in place.other


def test_two_entries_for_one_town_are_one_place():
    [place] = join(
        [geo(1, "French Stones", 20.0, people=9000, other=["Pandanagara"]), geo(2, "Pandanagara", 20.01, people=20000)],
        [mapped(7, "Pandanagara", 20.01)],
        {},
    )
    assert place.id == 2
    assert place.people == 20000
    assert "French Stones" in place.other


def test_the_people_of_a_whole_district_are_not_those_of_its_town():
    town, district = geo(1, "Kallapur", 20.0, people=40_000), geo(2, "Kallapur", 20.02, people=1_700_000)
    [place] = join([district, town], [mapped(7, "Kallapur", 20.0)], {})
    assert (place.id, place.people) == (1, 40_000)


def test_the_name_at_wikidata_helps_to_recognise_a_town():
    twin = mapped(7, "Vasaipur-Virapur", 20.0, kind="city")
    known = {"Q1": {"geonames": ["1"], "other": [], "english": "Vasaipur-Virapur"}}
    [place] = join([geo(1, "Virapur", 20.0 + 5 * KM, people=1_200_000)], [twin], known)
    assert (place.id, place.lat) == (1, 20.0)


def test_the_very_same_name_up_to_five_km_away_is_the_same_town():
    where = {7: 20.0, 8: 20.0 + 4.5 * KM, 9: 20.0 - 7 * KM}
    towns = [mapped(number, "Samepur", lat, people=9_000 - number) for number, lat in where.items()]
    alike = mapped(10, "Samerpur", 20.0, lon=80.0 + 4 * KM, wikidata="Q1")
    assert sorted(place.id for place in join([], [*towns, alike], {})) == [-10, -9, -7]


def test_a_census_town_that_only_wikidata_has_is_added():
    def town(number, name, lat, census=True):
        return {"wikidata": f"Q{number}", "name": name, "census": census, "lat": lat, "lon": 80.0}

    towns = [
        town(1, "Newpur (CT)", 20.2),
        town(2, "Temple", 20.1, census=False),  # what is only a town there can be a temple or a sports ground
        town(3, "Maptown", 20.0 + 8 * KM),  # the map has it, and this position is wrong
        town(4, "Quarterpur", 22.0 + 1.5 * KM),
    ]
    on_map = [mapped(7, "Maptown", 20.0), mapped(8, "Citypur", 22.0, kind="city", people=500_000)]
    places = join([], on_map, {}, towns)
    assert sorted(place.id for place in places) == [-(10**12 + 1), -8, -7]
    new = min(places, key=lambda place: place.id)
    assert (new.names, new.kind, new.state, new.numbers) == ({"w": "Newpur"}, "", "Karnataka", {"Q1"})


def test_one_entry_of_geonames_never_belongs_to_two_places():
    towns = [mapped(7, "Kumilpur", 20.0), mapped(8, "Lakeside", 20.0 + 5 * KM, other=["Kumilpur"])]
    places = join([geo(1, "Kumilpur", 20.0 + 2.2 * KM, people=0)], towns, {})
    assert sorted((place.id, place.names["o"]) for place in places) == [(-8, "Lakeside"), (1, "Kumilpur")]


def test_a_town_twice_on_the_map_keeps_its_number_and_its_people_from_geonames():
    city, copy = mapped(7, "Ajpur", 20.0, kind="city", people=900_000), mapped(8, "Ajpur", 20.02)
    [place] = join([geo(1, "Ajpur", 20.02, people=300_000)], [city, copy], {})
    assert (place.id, place.people, place.lat) == (1, 300_000, 20.0)


def test_a_village_on_the_map_with_the_people_of_its_district_has_no_number_of_people():
    villages = [mapped(n, f"Name{n}pur", 20.0 + n, kind="village", people=people) for n, people in ((1, 80_000), (2, 9_000))]
    town = mapped(3, "Townpur", 23.0, people=80_000)
    assert sorted(place.people for place in join([], [*villages, town], {})) == [0, 9_000, 80_000]


def test_the_same_town_twice_on_the_map_is_one_place():
    places = join([], [mapped(7, "Ramanagara", 20.0), mapped(8, "Rāmanagara", 20.01)], {})
    assert len(places) == 1


def test_names_that_only_look_alike_nearby_stay_apart():
    towns = [mapped(7, "Rampur Kalan", 20.0), mapped(8, "Rampur Khurd", 20.01)]
    assert len(join([], towns, {})) == 2


def test_towns_and_seats_that_only_the_map_has_are_added_but_not_every_village():
    places = join(
        [geo(5, "Zerotown", 20.5, people=0, other=["Oldzero"])],
        [
            mapped(7, "Maptown", 20.0),
            mapped(8, "Hamlet", 20.1, kind="village"),
            mapped(9, "Seatpur", 20.2, kind="village", seat=True, people=4000),
            mapped(10, "Zerotown", 20.5),
        ],
        {},
    )
    assert names(places) == ["Maptown", "Seatpur", "Zerotown"]
    assert {place.id for place in places} == {-7, -9, 5}  # GeoNames knows the last one, but not its people
    assert next(place for place in places if place.id == 5).other == ["Oldzero"]


def test_a_village_with_many_people_or_with_a_known_name_is_listed():
    villages = [
        mapped(1, "Hamlet", 20.0, kind="village", people=4000),
        mapped(2, "Bigvillage", 21.0, kind="village", people=5000),
        mapped(3, "Knownpur", 22.0, kind="village", wikidata="Q3", hindi="ज्ञानपुर"),
        mapped(4, "Numbered", 23.0, kind="village", wikidata="Q4"),
    ]
    assert names(join([], villages, {})) == ["Bigvillage", "Knownpur"]


def test_a_village_that_wikidata_calls_a_town_is_listed():
    villages = [
        mapped(1, "Halebeedu", 20.0, kind="village"),
        mapped(2, "Elsewhere", 20.01, kind="village"),
        mapped(3, "Halebidu", 25.0, kind="village"),
    ]
    [place] = join([], villages, {}, [{"wikidata": "Q1", "name": "Halebidu", "census": False, "lat": 20.02, "lon": 80.0}])
    assert place.id == -1
    assert place.numbers == {"Q1"}  # its names in Kannada and Hindi are found with this number


def test_a_town_that_only_the_map_knows_needs_support_beside_a_city_and_with_a_strange_name():
    city = mapped(1, "Bigcity", 20.0, kind="city", people=1_000_000)
    lonely = [mapped(2, "Hillpur", 25.0), mapped(3, "Happy Marriage Garden", 26.0), mapped(4, "Edgepur", 20.0 + 3 * KM)]
    assert names(join([], [city, *lonely], {})) == ["Bigcity", "Hillpur"]
    assert "Edgepur" in names(join([], [city, lonely[2] | {"people": 9000}], {}))
    assert "Edgepur" in names(join([], [city, lonely[2] | {"wikidata": "Q4"}], {}))
    assert "Edgepur" in names(join([geo(4, "Edgepura", 20.0 + 3 * KM, people=0)], [city, lonely[2]], {}))


def test_a_town_the_map_does_not_have_stays_and_gets_the_state_around_it():
    nearby = [mapped(n, f"Village {n}", 20.0 + n * KM, kind="village", state="Odisha") for n in range(1, 4)]
    [place] = join([geo(1, "Lonely", 20.0)], nearby, {})
    assert (place.id, place.kind, place.state, place.lat) == (1, "", "Odisha", 20.0)


# --- the right place among several ---


def test_the_nearest_namesake_is_the_right_one_even_if_a_town_is_not_far():
    places = join(
        [geo(1, "Rampur", 20.0)],
        [
            mapped(7, "Rampur", 20.0 + 7 * KM, people=9000),
            mapped(8, "Rampur", 20.001, kind="village", state="Odisha"),
        ],
        {},
    )
    assert {(place.id, place.state) for place in places} == {(1, "Odisha"), (-7, "Karnataka")}


def test_a_wrong_position_is_repaired_when_wikidata_says_it_is_the_same_town():
    geonames = [geo(1, "Kalipur", 20.0)]
    town = mapped(7, "Kalipur", 20.0 + 16 * KM, wikidata="Q1")
    items = {"Q1": {"geonames": ["1"], "other": [], "english": "Kalipur"}}
    [place] = join(geonames, [town], items)
    assert (place.id, place.lat) == (1, town["lat"])
    assert len(join(geonames, [town], {})) == 2  # without it they are two places with one name


def test_a_large_place_that_is_not_on_the_map_is_the_double_of_a_town_of_the_same_size():
    town, village = mapped(7, "Bagapur", 23.0), mapped(8, "Somewhere", 20.01, kind="village")
    right, wrong = geo(1, "Bagapur", 23.0, people=112_000), geo(2, "Bagapur", 20.0, people=91_000)
    [place] = join([right, wrong], [town, village], {})
    assert (place.id, place.lat, place.people) == (1, 23.0, 112_000)
    small = [right | {"people": 24_000}, wrong | {"people": 23_000}]  # small towns are often missing on the map
    assert len(join(small, [town, village], {})) == 2


def test_a_large_city_has_no_neighbour_of_the_same_name():
    junction = mapped(8, "Hanumanpur", 20.0 + 6 * KM, kind="city", people=130_000)
    assert len(join([geo(1, "Hanumanpur", 20.0, people=150_000)], [mapped(7, "Hanumanpur", 20.0), junction], {})) == 1
    assert len(join([geo(1, "Hanumanpur", 20.0, people=50_000)], [mapped(7, "Hanumanpur", 20.0), junction], {})) == 1
    small = junction | {"people": 30_000}
    assert len(join([geo(1, "Hanumanpur", 20.0, people=50_000)], [mapped(7, "Hanumanpur", 20.0), small], {})) == 2


def test_an_older_spelling_does_not_have_to_be_exact():
    [place] = join([geo(1, "Closepeth", 20.0, other=["Ramanagaram"])], [mapped(7, "Ramanagara", 20.01)], {})
    assert (place.id, place.names["o"]) == (1, "Ramanagara")


def test_a_town_far_from_its_position_is_recognised_by_its_people():
    village = mapped(8, "Somewhere", 20.01, kind="village")
    town = mapped(7, "Bagapur", 23.0, people=112_000)
    [place] = join([geo(1, "Bagapur", 20.0, people=91_000)], [town, village], {})
    assert (place.id, place.lat) == (1, 23.0)
    assert len(join([geo(1, "Bagapur", 20.0, people=9_000)], [town, village], {})) == 2  # a village of the same name
    abroad = town | {"state": "Odisha"}
    assert len(join([geo(1, "Bagapur", 20.0, people=91_000)], [abroad, village], {})) == 2


def test_remarks_do_not_make_another_place_and_a_place_without_latin_letters_is_left_out():
    towns = [mapped(7, "Shimlapur", 20.0), mapped(8, "Shimlapur (urban)", 20.01)]
    nameless = [mapped(9, "होसपेट", 21.0), mapped(10, "15882", 22.0)]
    assert names(join([], towns + nameless, {})) == ["Shimlapur"]


def test_a_doubtful_town_with_the_name_of_a_known_one_is_that_town():
    known = mapped(7, "Srinagar", 20.0, people=20_000)
    assert len(join([], [known, mapped(8, "Srinagar Garhwal", 20.0 + 5 * KM)], {})) == 1
    assert len(join([], [known, mapped(8, "Srinagar Garhwal", 20.0 + 15 * KM)], {})) == 2
    assert len(join([], [known, mapped(8, "Srinagar Garhwal", 20.0 + 5 * KM, people=9000)], {})) == 2


# --- quarters of cities ---


def test_quarters_of_a_large_city_are_not_towns_but_its_neighbours_are():
    places = join(
        [
            geo(1, "Bigcity", 20.0, people=1_000_000),
            geo(2, "Eastend", 20.0 + 3 * KM, people=30_000, quarter=True),
            geo(3, "Westend", 20.0 - 4 * KM, people=30_000),
            geo(4, "Neartown", 20.0, 80.04, people=30_000),
            geo(5, "Fartown", 20.0 + 30 * KM, people=30_000),
        ],
        [
            mapped(7, "Bigcity", 20.0, kind="city"),
            mapped(8, "Westend", 20.0 - 4 * KM, kind="suburb"),
            mapped(9, "Neartown", 20.0, 80.04),
            mapped(10, "Fartown", 20.0 + 30 * KM, kind="suburb"),  # 30 km away it is a town of its own
        ],
        {},
    )
    assert names(places) == ["Bigcity", "Fartown", "Neartown"]


def test_a_wrong_number_of_people_does_not_make_a_quarter_a_city():
    places = join(
        [
            geo(1, "Bigcity", 20.0, people=1_000_000),
            geo(2, "Eastend", 20.0 + 3 * KM, people=900_000),
            geo(3, "Subdistrict", 20.0 - 3 * KM, people=2_000_000),
            geo(4, "Edge", 20.0 + 8 * KM, people=7_000),
        ],
        [mapped(7, "Bigcity", 20.0, kind="city"), mapped(8, "Eastend", 20.0 + 3 * KM, kind="suburb")],
        {},
    )
    assert names(places) == ["Bigcity"]


def test_a_town_beside_a_city_that_the_map_misses_is_kept_when_wikidata_knows_it():
    geonames = [geo(1, "Bigcity", 20.0, people=200_000), geo(2, "Rishrapur", 20.0 + 2 * KM, people=117_000)]
    city = mapped(7, "Bigcity", 20.0, kind="city")
    assert names(join(geonames, [city], {})) == ["Bigcity"]
    known = {"Q2": {"geonames": ["2"], "other": [], "english": "Rishrapur"}}
    assert names(join(geonames, [city], known)) == ["Bigcity", "Rishrapur"]


def test_a_part_of_a_twin_city_can_still_be_found():
    [place] = join(
        [geo(1, "Vasai-Virar", 20.0, people=1_200_000), geo(2, "Virar", 20.0 + 2 * KM, people=300_000)],
        [mapped(7, "Vasai-Virar", 20.0, kind="city")],
        {},
    )
    assert "Virar" in place.other


def test_a_cantonment_is_not_listed():
    assert join([geo(1, "Anytown Cantonment", 20.0)], [mapped(7, "Anytown Cantt", 21.0)], {}) == []
