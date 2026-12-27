"""The lights in these tests are invented."""

import json
from datetime import date
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from pipeline import daylight
from pipeline.daylight import SIZE, main, new, publish, take
from pipeline.looks import Look
from pipeline.pictures import NoAnswer
from pipeline.sentinel import Scene

LIGHT = {"id": 100_007, "lat": 20.0, "lon": 80.0, "light": 9.5, "before": 0.4}
SOIL, WOODS, HALLS = (0.17, 0.12, 0.08), (0.03, 0.05, 0.02), (0.6, 0.6, 0.6)


def scene(day):
    scene = Scene(f"scene of {day}", date.fromisoformat(day), 0, 0.0, 44)
    return Look(scene, hidden=0.0, red=0.03, blue=0.02, bright=0.12, contrast=0.14)


class Satellite:
    """Has woods in the west and fields in the east, and later a factory in the middle."""

    def __init__(self, before="2016-01-10", after="2026-01-14"):
        self.days, self.asked, self.limits, self.silent = (before, after), [], [], False

    def choose(self, square, *, until=None):
        self.limits.append(until)
        return tuple(scene(day) if day and (not until or day < str(until) or day > "2025") else None for day in self.days)

    def crop(self, scene, square, size):
        self.asked.append((square.lat, square.lon, str(scene.day)))
        if self.silent:
            raise NoAnswer("busy")
        ground = np.full((size, size, 3), SOIL, np.float32)
        ground[:, : size // 3] = WOODS
        if scene.day.year > 2020:
            ground[size * 2 // 5 : size * 3 // 5, size * 2 // 5 : size * 3 // 5] = HALLS
        return ground, np.full((size, size), 5, np.uint8)


@pytest.fixture
def satellite(monkeypatch, tmp_path):
    made = Satellite()
    monkeypatch.setattr(daylight, "choose", lambda *asked, **more: made.choose(*asked, **more))
    monkeypatch.setattr(daylight, "crop", lambda *asked: made.crop(*asked))
    monkeypatch.setattr(daylight, "room", lambda lat, lon, most: most)
    monkeypatch.setenv("LIT_WORK", str(tmp_path / "work"))
    monkeypatch.setenv("LIT_SITE", str(tmp_path / "site"))
    (tmp_path / "work" / "daylight").mkdir(parents=True)
    return made


@pytest.fixture
def folder(tmp_path):
    return tmp_path / "work" / "daylight"


def names(folder):
    return sorted(path.name for path in folder.iterdir())


def pixels(path):
    with Image.open(path) as picture:
        assert picture.format == "WEBP"
        return np.asarray(picture.convert("RGB"))


def test_a_light_gets_two_pictures_and_a_note_with_their_dates(satellite, folder):
    note = take(LIGHT, folder)
    assert names(folder) == ["100007-after.webp", "100007-before.webp", "100007.json"]
    assert note == json.loads((folder / "100007.json").read_text())
    assert (note["before"]["date"], note["after"]["date"]) == ("2016-01-10", "2026-01-14")
    before, after = (pixels(folder / f"100007-{name}.webp") for name in ("before", "after"))
    assert before.shape == after.shape == (SIZE, SIZE, 3) == (500, 500, 3)
    middle, edge = (slice(225, 275),) * 2, (slice(0, 50), slice(400, 450))
    assert after[middle].mean() > before[middle].mean() + 80  # the factory
    assert np.abs(after[edge].mean((0, 1)) - before[edge].mean((0, 1))).max() < 3  # and the same fields


def test_without_an_old_picture_there_is_only_the_new_one(satellite, folder):
    take(LIGHT, folder)
    satellite.days = (None, "2026-01-14")
    note = take(LIGHT, folder)
    assert note["before"] is None
    assert names(folder) == ["100007-after.webp", "100007.json"]  # also no old file that is left from before


def test_a_place_that_was_never_clear_has_a_note_and_no_picture(satellite, folder):
    satellite.days = (None, None)
    note = take(LIGHT, folder, sheet=True)
    assert note["before"] is None and note["after"] is None
    assert names(folder) == ["100007.json", "100007.webp"]


def test_there_is_no_note_and_no_half_picture_when_the_server_goes_away(satellite, folder):
    satellite.silent = True
    with pytest.raises(NoAnswer):
        take(LIGHT, folder)
    assert names(folder) == []


def test_a_break_leaves_no_half_picture_and_no_note(satellite, folder, monkeypatch):
    take(LIGHT, folder)
    whole = {name: (folder / name).read_bytes() for name in names(folder) if name.endswith(".webp")}
    (folder / "100007.json").unlink()

    def full(file, content):
        with file.open("wb") as half:
            half.write(content[:50])
        raise OSError("no space left on device")

    monkeypatch.setattr(Path, "write_bytes", full)
    with pytest.raises(OSError):
        take(LIGHT, folder)
    assert {name: (folder / name).read_bytes() for name in whole} == whole
    assert not (folder / "100007.json").exists()  # so it is made again


def test_a_sheet_shows_the_place_before_and_now_and_its_middle_from_nearer(satellite, folder):
    take(LIGHT, folder, sheet=True)
    sheet = pixels(folder / "100007.webp")
    height, width, _ = sheet.shape
    assert 1200 < width <= 1568 and 400 < height < 600  # as large as a reader sees it without making it smaller
    side = (width - 2 * daylight.GAP) // 3
    before, now, near = (sheet[:side, left : left + side] for left in (n * (side + daylight.GAP) for n in range(3)))
    white = [(part.min(axis=-1) > 200).mean() for part in (before, now, near)]
    assert white[0] == 0 and 0.03 < white[1] < 0.05 and 0.2 < white[2] < 0.3  # the halls, 1 km wide
    assert (sheet[side:].max(axis=-1) > 150).any()  # the dates


# --- for the website ---

NAMED = LIGHT | {"since": 2018, "building_began": None}


def test_the_pictures_from_the_search_for_names_are_used_again(satellite, folder):
    take(LIGHT, folder)
    asked = len(satellite.asked)
    day = publish(NAMED)
    assert len(satellite.asked) == asked
    assert day == {
        "across": 5.0,
        "before": {"file": "daylight/100007-before.webp", "date": "2016-01-10"},
        "after": {"file": "daylight/100007-after.webp", "date": "2026-01-14"},
    }
    shown = folder.parents[1] / "site"
    for one in (day["before"], day["after"]):
        assert (shown / one["file"]).read_bytes() == (folder / one["file"].split("/")[1]).read_bytes()


def test_closed_land_beside_a_light_is_not_in_its_pictures(satellite, folder, monkeypatch):
    take(LIGHT, folder)
    monkeypatch.setattr(daylight, "room", lambda lat, lon, most: 2.09)
    day = publish(NAMED)
    assert day["across"] == 3.4  # 1.7 km to each side
    for name in ("before", "after"):
        small, whole = pixels(folder.parents[1] / "site" / day[name]["file"]), pixels(folder / f"100007-{name}.webp")
        assert small.shape == (340, 340, 3)
        assert np.abs(small.astype(int) - whole[80:-80, 80:-80]).mean() < 3  # the middle, packed once more


def test_a_light_with_closed_land_too_near_has_no_picture(satellite, folder, monkeypatch):
    publish(NAMED)
    assert names(folder.parents[1] / "site" / "daylight") == ["100007-after.webp", "100007-before.webp"]
    monkeypatch.setattr(daylight, "room", lambda lat, lon, most: 1.4)  # the map knows more than it did before
    assert not {"before", "after"} & publish(NAMED).keys()
    assert names(folder.parents[1] / "site" / "daylight") == []


def test_a_picture_in_which_the_building_has_begun_is_not_from_before(satellite, folder):
    take(LIGHT, folder)
    day = publish(NAMED | {"building_began": "2016-01"})
    assert satellite.limits == [None, date(2016, 1, 1)]
    assert "before" not in day
    assert names(folder.parents[1] / "site" / "daylight") == ["100007-after.webp"]
    publish(NAMED | {"building_began": "2016-01"})
    assert len(satellite.limits) == 2  # now it is known that there is no older one


def test_the_time_before_ends_with_the_year_in_which_the_light_came(satellite, folder):
    publish(NAMED | {"since": 2017, "building_began": "2017-10"})
    publish(NAMED | {"since": 2016, "building_began": "2015-12"})
    assert satellite.limits == [date(2017, 1, 1), date(2015, 12, 1)]


@pytest.mark.parametrize("since", ["before 2012", None])
def test_beside_villages_the_time_before_ends_with_the_three_years_in_which_most_of_the_light_came(satellite, folder, since):
    publish(NAMED | {"since": since, "came": 2023})
    publish(NAMED | {"since": since, "came": 2023, "building_began": "2015-12"})
    assert satellite.limits == [date(2022, 1, 1), date(2015, 12, 1)]


def test_a_picture_that_shows_the_work_already_is_not_from_before(satellite, folder):
    """Somebody has seen it on the sheet, although the light came later."""
    take(LIGHT, folder)
    assert "before" not in publish(NAMED | {"work_seen": "2016-01-10"})
    assert satellite.limits == [None, date(2016, 1, 10)]


def test_nobody_is_asked_for_a_picture_from_before_the_first_ones(satellite, folder):
    """The light was there when the satellite came."""
    take(LIGHT, folder)
    day = publish(NAMED | {"since": 2015})
    assert "after" in day and "before" not in day
    assert satellite.limits == [None]


def test_an_older_picture_is_looked_for_again_when_the_building_began_later_than_thought(satellite, folder):
    publish(NAMED | {"building_began": "2015"})
    assert "before" in publish(NAMED | {"building_began": "2017"})


# --- all of them ---


def light(number, bright=9.5, before=0.4):
    return LIGHT | {"id": number, "light": bright, "before": before, "lat": 20 + number / 1e6}


def test_new_lights_are_four_times_as_bright_as_before_and_bright_enough_to_matter():
    lights = [light(1, 3.0, 0.75), light(2, 3.0, 0.76), light(3, 2.99, 0.1), light(4, 30.0, 8.0)]
    assert [one["id"] for one in new(lights)] == [1]


@pytest.fixture
def look(folder):
    """Starts the program with --look in a country with these lights."""

    def start(*lights, **limits):
        (folder.parent / "lights.json").write_text(json.dumps({"lights": lights}))
        return main(["--look", *(word for name, limit in limits.items() for word in (f"--{name}", str(limit)))])

    return start


def test_look_makes_pictures_of_all_new_lights_and_a_list_of_their_dates(satellite, folder, look):
    assert look(light(100_009), light(100_002), light(100_004, bright=1.0)) == 0
    listed = json.loads((folder / "look.json").read_text())
    assert [one["id"] for one in listed["lights"]] == [100_002, 100_009]
    assert listed["lights"][0]["before"]["date"] == "2016-01-10"
    assert listed["credit"] == "Daytime pictures: contains modified Copernicus Sentinel data 2016, 2026"
    assert "100002.webp" in names(folder) and "100009-before.webp" in names(folder)
    assert not (folder.parents[1] / "site").exists()  # nobody has checked what stands there


def test_a_finished_light_is_not_asked_for_again(satellite, look):
    look(light(100_002))
    asked = len(satellite.asked)
    look(light(100_002), light(100_009))
    assert len(satellite.asked) == asked + 2


def test_one_light_without_an_answer_does_not_cost_the_others(satellite, folder, look, capsys):
    choose = satellite.choose

    def sometimes(square, **more):
        if square.lat == light(100_002)["lat"]:
            raise NoAnswer("busy")
        return choose(square, **more)

    satellite.choose = sometimes
    assert look(light(100_002), light(100_009)) == 1
    assert [one["id"] for one in json.loads((folder / "look.json").read_text())["lights"]] == [100_009]
    satellite.choose = choose
    assert look(light(100_002), light(100_009)) == 0


def test_after_so_many_minutes_no_other_light_is_begun(satellite, folder, look, monkeypatch, capsys):
    """GitHub stops a machine after two hours, and everything on it is lost. With a server that hangs it takes so long."""
    lights = [light(100_000 + n) for n in range(4)]
    clock = iter([0, 1, 5399, 5401, 5402])
    monkeypatch.setattr(daylight, "monotonic", lambda: next(clock))
    assert look(*lights, minutes=90) == 1
    assert "2 lights are not finished" in capsys.readouterr().out
    assert [one["id"] for one in json.loads((folder / "look.json").read_text())["lights"]] == [100_000, 100_001]
    monkeypatch.setattr(daylight, "monotonic", lambda: 0)
    assert look(*lights, minutes=90) == 0


def test_several_machines_can_share_the_work(satellite, folder, look):
    lights = [light(100_000 + n) for n in range(5)]
    look(*lights, part="2/3")
    assert {name[:6] for name in names(folder) if name != "look.json"} == {"100001", "100004"}
    look(*lights, part="1/3")
    look(*lights, part="3/3")
    assert len(json.loads((folder / "look.json").read_text())["lights"]) == 5


def test_nothing_that_is_printed_tells_where_a_light_is(satellite, look, capsys):
    look(LIGHT | {"id": 100_002, "lat": 21.3456, "lon": 79.8765})
    said = capsys.readouterr().out
    assert "100002" in said
    assert "21.3" not in said and "79.8" not in said
