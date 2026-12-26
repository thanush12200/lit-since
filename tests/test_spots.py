"""The lights in these tests are invented."""

import numpy as np
import pytest

from pipeline.near import KM, Around
from pipeline.pictures import CELL, Window, to_grey
from pipeline.spots import find, number

WINDOW = Window.around(20.0, 80.0, 100)
MIDDLE = 100  # the column and the row of 20 N, 80 E
CELL_KM = CELL * KM


def picture(*lights, ground=0.3):
    """Round lights: each with its column and row from the middle, its brightness and its width in cells."""
    y, x = np.mgrid[:201, :201] - MIDDLE
    total = np.full((201, 201), ground)
    for column, row, peak, width in lights:
        total += peak * np.exp(-((x - column) ** 2 + (y - row) ** 2) / (2 * width**2))
    return to_grey(total)


def town(column, row, number=1, people=20_000, name="Town"):
    """A town in the middle of a cell."""
    lat, lon = WINDOW.place(MIDDLE + column, MIDDLE + row)
    return {"id": number, "name": name, "state": "Karnataka", "lat": lat, "lon": lon, "people": people}


def spot(grey, place, *others):
    """Where the light of a place is, from the middle, and how bright."""
    near = Around(others, lambda other: (other["lat"], other["lon"]))
    x, y, light = find(grey, place["lat"], place["lon"], near, WINDOW)
    return x - MIDDLE, y - MIDDLE, light


# --- the light of one place ---


def test_the_light_is_the_brightest_box_near_the_place():
    x, y, light = spot(picture((3, -2, 20, 3)), town(0, 0))
    assert (x, y) == (3, -2)
    assert light == pytest.approx(12, abs=2)  # the mean of 81 cells is less than the peak


def test_a_light_further_away_than_three_km_is_not_the_light_of_the_place():
    x, y, light = spot(picture((0, 14, 20, 2)), town(0, 0))
    assert light < 1.3
    assert np.hypot(x, y) * CELL_KM <= 3


def test_a_dark_place_keeps_its_own_position():
    assert spot(picture(), town(5, 7))[:2] == (5, 7)


def test_a_small_town_beside_a_large_one_keeps_its_own_light():
    both = picture((0, 0, 4, 2), (13, 0, 60, 4))
    large = town(13, 0)
    assert spot(both, town(0, 0), large)[:2] != spot(both, town(0, 0))[:2]
    x, y, _ = spot(both, town(0, 0), large)
    assert abs(x) <= 1 and abs(y) <= 1


def test_on_the_slope_of_a_large_town_a_place_without_light_takes_the_light_where_it_stands():
    slope = picture((13, 0, 60, 5))
    assert spot(slope, town(0, 0), town(13, 0))[:2] == (0, 0)


def test_a_light_nobody_else_lives_at_belongs_to_the_place_even_if_its_middle_is_further_away():
    assert spot(picture((9, 0, 60, 5)), town(0, 0), town(40, 40))[0] == 6  # as near to the middle as 3 km allow


def test_the_light_of_the_barracks_beside_a_town_is_not_the_light_of_the_town():
    grey = picture((-3, 0, 10, 1.5), (5, 0, 60, 1.5))
    fence = WINDOW.place(MIDDLE + 3, MIDDLE)[1]

    def shut(lat, lon):
        return lon > fence

    lights, free = number([town(0, 0)], grey, {}, WINDOW)
    assert lights[0]["x"] == MIDDLE + 5
    last = {"lights": lights, "next_light": free}
    [own], _ = number([town(0, 0)], grey, last, WINDOW, shut)
    assert (own["id"], own["x"]) == (free, MIDDLE)
    [inside], _ = number([town(5, 0)], grey, last, WINDOW, shut)  # the town itself stands behind the fence
    assert (inside["id"], inside["x"]) == (0, MIDDLE + 5)


# --- lights that several places share, and their numbers ---


def numbers(lights):
    return {light["name"]: light["id"] for light in lights}


def test_a_shared_light_is_the_brightest_spot_and_has_the_name_of_the_largest_place():
    grey = picture((0, 0, 30, 1.5), (8, 8, 60, 1.5))  # the boxes have one cell in common
    places = [town(0, 0, 1, people=90_000, name="City"), town(8, 8, 2, people=5_000, name="Works")]
    [light], _ = number(places, grey, {}, WINDOW)
    assert (light["x"], light["y"], light["name"]) == (MIDDLE + 8, MIDDLE + 8, "City")
    assert light["places"] == [1, 2]


def test_a_town_that_people_know_names_the_light_it_shares_with_a_larger_village():
    village = town(0, 0, 1, people=60_000, name="Villagepur") | {"kind": "village", "hindi": "", "kannada": ""}
    known = town(2, 0, 2, people=30_000, name="Townpur") | {"kind": "town", "hindi": "टाउनपुर", "kannada": ""}
    uncounted = known | {"people": 0}
    for other in (known, uncounted):
        [light], _ = number([village, other], picture((0, 0, 30, 3)), {}, WINDOW)
        assert (light["name"], light["places"]) == ("Townpur", [2, 1])
    [light], _ = number([village | {"people": 900_000}, known], picture((0, 0, 30, 3)), {}, WINDOW)
    assert light["name"] == "Villagepur"


def test_a_light_stays_when_its_neighbour_becomes_a_little_brighter():
    places = [town(0, 0, 1, people=90_000, name="City"), town(8, 8, 2, people=5_000, name="Works")]
    first, free = number(places, picture((0, 0, 31, 1.5), (8, 8, 30, 1.5)), {}, WINDOW)
    last = {"lights": first, "next_light": free}
    [same], _ = number(places, picture((0, 0, 30, 1.5), (8, 8, 32, 1.5)), last, WINDOW)
    assert (same["id"], same["x"]) == (first[0]["id"], MIDDLE)
    [other], _ = number(places, picture((0, 0, 30, 1.5), (8, 8, 60, 1.5)), last, WINDOW)
    assert (other["id"], other["x"]) == (free, MIDDLE + 8)


def test_places_whose_boxes_meet_share_one_light():
    grey = picture((0, 0, 30, 3), (30, 0, 30, 3))
    places = [
        town(6, 0, 1, people=5_000, name="Village"),
        town(0, 0, 2, people=90_000, name="City"),
        town(30, 0, 3, people=7_000, name="Far"),
    ]
    lights, _ = number(places, grey, {}, WINDOW)
    assert [(light["name"], light["places"]) for light in lights] == [("City", [2, 1]), ("Far", [3])]
    city = lights[0]
    assert places[0]["light"] == places[1]["light"] == city["id"] != places[2]["light"]
    assert (city["x"], city["y"], city["state"]) == (MIDDLE, MIDDLE, "Karnataka")
    assert (city["lat"], city["lon"]) == pytest.approx((places[1]["lat"], places[1]["lon"]), abs=0.0001)


def test_two_boxes_meet_when_they_have_at_least_one_row_and_column_in_common():
    places = [town(0, 0, 1), town(8, 8, 2), town(-9, 0, 3), town(0, 9, 4)]
    lights, _ = number(places, picture(), {}, WINDOW)
    assert sorted(light["places"] for light in lights) == [[1, 2], [3], [4]]


def test_numbers_stay_and_a_new_town_gets_a_new_one():
    grey = picture((0, 0, 30, 3), (30, 0, 30, 3), (0, -40, 30, 3))
    first, free = number([town(0, 0, 1, name="A"), town(30, 0, 2, name="B")], grey, {}, WINDOW)
    last = {"lights": first, "next_light": free}
    places = [town(0, -40, 3, people=900_000, name="New"), town(0, 0, 1, name="A"), town(30, 0, 2, name="B")]
    lights, free = number(places, grey, last, WINDOW)
    assert numbers(lights) == {"A": 0, "B": 1, "New": 2}
    assert free == 3


def test_new_numbers_run_from_north_to_south_whatever_the_size_of_the_towns():
    places = [town(5, 60, 1, people=900_000, name="South"), town(40, -60, 2, name="East"), town(-40, -58, 3, name="West")]
    lights, _ = number(places, picture(), {}, WINDOW)
    assert numbers(lights) == {"West": 0, "East": 1, "South": 2}
    assert [light["id"] for light in lights] == [0, 1, 2]
    assert [place["light"] for place in places] == [2, 1, 0]


def test_a_number_always_means_the_same_cell():
    last = {"lights": [{"id": 5, "x": MIDDLE + 2, "y": MIDDLE}], "next_light": 6}
    [near], _ = number([town(0, 0)], picture((0, 0, 30, 4)), last, WINDOW)
    assert (near["id"], near["x"]) == (5, MIDDLE + 2)  # nearly as bright as the best cell: the river can stay
    [moved], free = number([town(0, 0)], picture((-2, 0, 30, 4)), last, WINDOW)
    assert (moved["id"], moved["x"], free) == (6, MIDDLE - 2, 7)


def test_the_number_of_a_light_that_is_gone_is_never_used_again():
    grey = picture((0, 0, 30, 3), (30, 0, 30, 3))
    last = {"lights": [{"id": 0, "x": MIDDLE, "y": MIDDLE}], "next_light": 8}  # 7 was the last one, and is gone
    lights, free = number([town(0, 0, 1, name="A"), town(30, 0, 2, name="B")], grey, last, WINDOW)
    assert (numbers(lights), free) == ({"A": 0, "B": 8}, 9)


def test_making_the_file_again_changes_nothing_and_two_lights_never_meet():
    rng = np.random.default_rng(1)
    spots = rng.integers(-60, 60, (60, 2))
    grey = picture(*((x, y, 5 + 40 * rng.random(), 2 + 3 * rng.random()) for x, y in spots))
    places = [town(x, y, n, people=int(rng.integers(5_000, 90_000)), name=str(n)) for n, (x, y) in enumerate(spots)]
    first, free = number(places, grey, {}, WINDOW)
    again, still = number(places[::-1], grey, {"lights": first, "next_light": free}, WINDOW)
    assert (again, still) == (first, free)

    elsewhere = [{"id": n, "x": int(x), "y": int(y)} for n, (x, y) in enumerate(rng.integers(40, 160, (400, 2)))]
    lights, _ = number(places, grey, {"lights": elsewhere, "next_light": 400}, WINDOW)
    cells = np.array([(light["x"], light["y"]) for light in lights])
    apart = np.abs(cells[:, None] - cells).max(axis=2)
    assert apart[~np.eye(len(cells), dtype=bool)].min() >= 9
    assert any(light["id"] < 400 for light in lights)
