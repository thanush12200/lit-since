"""The lights, towns and sites in these tests are invented."""

import json

import numpy as np
import pytest
from PIL import Image

from pipeline import lights
from pipeline.lights import find, tops
from pipeline.pictures import CELL, INDIA, Window, to_grey
from pipeline.spots import FIRST_FAR as FIRST

WINDOW = Window.around(20.0, 80.0, 150)
MIDDLE = 150  # the column and the row of 20 N, 80 E


def picture(*lamps, ground=0.3, size=301):
    """Round lights: each with its column and row from the middle, its brightness and its width in cells."""
    y, x = np.mgrid[:size, :size] - size // 2
    total = np.full((size, size), ground)
    for column, row, peak, width in lamps:
        total += peak * np.exp(-((x - column) ** 2 + (y - row) ** 2) / (2 * width**2))
    return to_grey(total)


def town(column, row, name="Town", people=60_000, state="Karnataka"):
    lat, lon = WINDOW.place(MIDDLE + column, MIDDLE + row)
    return {"name": name, "state": state, "lat": lat, "lon": lon, "people": people}


def site(column, row, name="Works", kind="factory", half=1):
    """A square site, `half` cells from its middle to its edge."""
    lat, lon = WINDOW.place(MIDDLE + column, MIDDLE + row)
    box = [lon - half * CELL, lat - half * CELL, lon + half * CELL, lat + half * CELL]
    return {"osm": "w1", "kind": kind, "name": name, "operator": "", "lat": lat, "lon": lon, "box": box}


@pytest.fixture(autouse=True)
def open_land(monkeypatch):
    """All land is open, and it is all in Karnataka."""
    monkeypatch.setattr(lights, "closed", lambda lat, lon: None)
    monkeypatch.setattr(lights, "state_of", lambda lat, lon: "Karnataka")


def lone(late, *towns, early=None, sites=(), factor=1.0):
    early = picture() if early is None else early
    towns = towns or (town(140, 140),)
    found, _ = find(late, early, factor, list(towns), list(sites), {}, WINDOW)
    return [(one["x"] - MIDDLE, one["y"] - MIDDLE) for one in found], found


# --- finding them ---


def test_a_light_far_from_every_town_is_found():
    places, [light] = lone(picture((10, -20, 30, 2)))
    assert places == [(10, -20)]
    assert light["light"] == pytest.approx(8.5, abs=1)  # the mean of the box of 81 cells
    assert (light["lat"], light["lon"]) == tuple(round(one, 4) for one in WINDOW.place(MIDDLE + 10, MIDDLE - 20))


def test_a_light_near_a_town_belongs_to_the_town():
    # one cell is 0.49 km from north to south
    assert lone(picture((0, 0, 30, 2)), town(0, 9))[0] == []
    assert lone(picture((0, 0, 30, 2)), town(0, 12))[0] == [(0, 0)]


def test_a_faint_light_is_left_out_because_nobody_could_tell_its_year():
    assert lone(picture((0, 0, 4, 2)))[0] == []
    assert lone(picture((0, 0, 6, 2)))[0] == [(0, 0)]


def test_the_lamps_of_one_site_are_one_light():
    [(x, y)] = lone(picture((0, 0, 30, 1), (5, 0, 20, 1), (0, 6, 15, 1)))[0]
    assert (x, y) == (2, 3)  # the box that holds all three of them


def test_lights_whose_boxes_do_not_meet_are_two_the_brighter_one_first():
    assert lone(picture((0, 0, 20, 1.5), (14, 0, 40, 1.5)))[0] == [(14, 0), (0, 0)]


def test_a_flat_top_is_one_light():
    flat = np.full((301, 301), 0.3)
    flat[144:157, 144:157] = 10  # 25 boxes in it are equally bright
    assert len(lone(to_grey(flat))[0]) == 1


def test_a_light_on_closed_land_is_left_out(monkeypatch):
    south = WINDOW.place(MIDDLE, MIDDLE + 10)[0]
    monkeypatch.setattr(lights, "closed", lambda lat, lon: "a prison" if lat < south else None)
    assert lone(picture((0, 0, 30, 2), (0, 40, 30, 2)))[0] == [(0, 0)]


def test_lights_are_found_across_the_strips_in_which_a_picture_is_read(monkeypatch):
    lamps = [(0, row, 30, 1.5) for row in (-60, -23, 0, 37, 70)] + [(0, -149, 30, 1.5), (0, 149, 30, 1.5)]
    whole = {one[:2] for one in tops(picture(*lamps))}
    monkeypatch.setattr(lights, "STRIP", 13)
    assert {one[:2] for one in tops(picture(*lamps))} == whole
    assert len(whole) == 7


# --- what is said about them ---


def test_the_light_of_2012_is_put_on_the_scale_of_today():
    [light] = lone(picture((0, 0, 30, 2)), early=picture((0, 0, 15, 2)), factor=1.2)[1]
    assert light["before"] == pytest.approx(0.6 * light["light"], rel=0.06)


def test_the_state_and_the_nearest_large_town_describe_where_a_light_is():
    village, city = town(0, 20, "Village", people=6_000), town(0, -60, "City", state="Kerala")
    [light] = lone(picture((0, 0, 30, 2)), village, city, town(100, 100, "Other city"))[1]
    assert (light["town"], light["km"], light["state"]) == ("City", 29, "Karnataka")


def test_a_harbour_in_the_sea_has_the_state_of_the_nearest_place(monkeypatch):
    monkeypatch.setattr(lights, "state_of", lambda lat, lon: "")
    port, inland = town(0, 20, "Port", people=6_000, state="Gujarat"), town(0, -60)
    [light] = lone(picture((0, 0, 30, 2)), port, inland)[1]
    assert light["state"] == "Gujarat"


def test_sites_are_sorted_by_the_distance_to_their_edge():
    small, large = site(4, 0, "Small"), site(9, 0, "Large", half=8)
    [light] = lone(picture((0, 0, 30, 2)), sites=[small, large, site(20, 0, "Far")])[1]
    assert [(one["name"], one["km"]) for one in light["near"]] == [("Large", 0.5), ("Small", 1.4)]


def test_a_light_can_have_nothing_near_it_on_the_map():
    assert lone(picture((0, 0, 30, 2)))[1][0]["near"] == []


# --- numbers ---


def test_a_number_always_means_the_same_cell():
    towns = [town(140, 140)]
    first, free = find(picture((0, 0, 30, 2), (50, 0, 20, 2)), picture(), 1, towns, [], {}, WINDOW)
    assert ([one["id"] for one in first], free) == ([FIRST, FIRST + 1], FIRST + 2)
    last = {"lights": first, "next_light": free}
    late = picture((50, 0, 40, 2), (-50, 0, 30, 2))
    second, free = find(late, picture(), 1, towns, [], last, WINDOW)
    assert ([one["id"] for one in second], free) == ([FIRST + 1, FIRST + 2], FIRST + 3)


# --- the file ---


def test_the_file_has_what_the_history_needs(tmp_path, monkeypatch):
    monkeypatch.setenv("LIT_WORK", str(tmp_path))
    (tmp_path / "eras").mkdir()
    (tmp_path / "osm").mkdir()
    column, row = INDIA.cell(20.0, 80.0)
    whole = np.full((INDIA.height, INDIA.width), 9, np.uint8)
    Image.fromarray(whole).save(tmp_path / "eras" / "early.png")
    whole[row - 150 : row + 151, column - 150 : column + 151] = picture((0, 0, 30, 2))
    Image.fromarray(whole).save(tmp_path / "eras" / "late.png")
    nights = {"late": ["2024-01-02", "2026-04-21"], "steady": {"factor": 1.1}}
    (tmp_path / "eras" / "eras.json").write_text(json.dumps(nights))
    (tmp_path / "towns.json").write_text(json.dumps({"lights": [], "places": [town(100, 100)]}))
    (tmp_path / "osm" / "sites.json").write_text(json.dumps({"sites": [site(0, 0)]}))
    lights.main()
    made = json.loads((tmp_path / "lights.json").read_text())
    [light] = made["lights"]
    assert (light["id"], light["x"], light["y"]) == (FIRST, column, row)
    assert light["near"][0]["name"] == "Works"
    assert made["next_light"] == FIRST + 1
    assert "OpenStreetMap" in made["credit"]
