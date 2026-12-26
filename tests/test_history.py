import json
import re
from datetime import date
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from pipeline import history
from pipeline.history import FIRST, LAST, brightness, lights_of, make, middle, slices, weeks, well_seen
from pipeline.pictures import NoPicture, Window, light, to_grey

SMALL = Window(56320, 11776, 96, 64)
LIGHTS = np.array([[7, 48, 30], [9, 30, 40]], np.int32)  # number, column and row


def grey_of(level):
    return int(to_grey(level))


# Every cell has a grey step of its own, so that a mix-up of rows or columns shows
PATTERN = np.add.outer(np.arange(64) // 4 * 6, np.arange(96) // 4) + 60


class Nasa:
    """Answers for both layers, like pipeline.pictures.ask, and remembers the nights it was asked for."""

    def __init__(self, level=5.0, cloudy=(), empty=(), broken=(), levels=None, pattern=None, cloudy_rows=0):
        self.level, self.cloudy, self.empty, self.broken = level, set(cloudy), set(empty), set(broken)
        self.levels = levels or {}
        self.pattern, self.cloudy_rows = pattern, cloudy_rows
        self.asked, self.patience = [], []

    def __call__(self, layer, night, box, size, kept=None, tries=4, wait=3):
        self.asked.append((layer, night))
        self.patience.append(sum(wait * attempt for attempt in range(tries)))
        if night in self.broken:
            raise NoPicture("the server answered 503")
        assert box == (SMALL.west, SMALL.south, SMALL.east, SMALL.north)
        picture = np.zeros((size[1], size[0], 4), np.uint8)
        if "Temp" in layer:
            assert size == (48, 32)
            if night not in self.cloudy:
                picture[self.cloudy_rows // 2 :] = 255
        else:
            assert size == (96, 64)
            if night not in self.empty:
                picture[...] = 255
                picture[..., :3] = grey_of(self.levels.get(night, self.level))
                if self.pattern is not None:
                    picture[..., :3] = self.pattern[..., None]
        return picture


def run(tmp_path, nasa, year=2013, lights=LIGHTS):
    make(year, lights, tmp_path, window=SMALL, ask=nasa)
    return np.load(tmp_path / "history" / f"{year}.npz"), np.asarray(Image.open(tmp_path / "history" / f"{year}.png"))


def test_there_are_771_weeks_and_each_belongs_to_one_year():
    assert (weeks()[0], weeks()[-1]) == (FIRST, LAST) == (date(2012, 1, 24), date(2026, 10, 27))
    assert len(weeks()) == 771
    assert {(b - a).days for a, b in zip(weeks(), weeks()[1:], strict=False)} == {7}
    assert sum(len(weeks(year)) for year in range(2012, 2027)) == 771
    assert (weeks(2013)[0], weeks(2013)[-1]) == (date(2013, 1, 1), date(2013, 12, 31))


def test_the_workflow_runs_every_year():
    workflow = (Path(__file__).parents[1] / ".github" / "workflows" / "history.yml").read_text()
    years = sorted({night.year for night in weeks()})
    assert json.loads(re.search(r'default: "(.+)"', workflow)[1]) == years
    assert f"seq {years[0]} {years[-1]}" in workflow


def test_a_slice_runs_from_west_to_east_with_the_light_in_the_middle():
    grey = np.full((64, 96), 24, np.uint8)
    grey[29:32, 48] = 255
    grey[29:32, 30] = 166
    got = light(slices(grey, LIGHTS)[0])
    assert got.shape == (48,)
    assert got.argmax() == 24
    assert got[6] == pytest.approx(9.9, abs=0.1)
    assert got[5] == got[7] == pytest.approx(0.35)


def test_a_slice_is_three_cells_high():
    grey = np.full((64, 96), 7, np.uint8)
    grey[30, 48] = 166
    assert light(slices(grey, LIGHTS)[0][24]) == pytest.approx(9.9 / 3, abs=0.1)
    grey[28] = grey[32] = 255
    assert light(slices(grey, LIGHTS)[0][24]) == pytest.approx(9.9 / 3, abs=0.1)


def test_brightness_is_the_mean_of_light_and_not_of_grey():
    grey = np.full((64, 96), 7, np.uint8)
    grey[26:35, 44:53] = 7
    grey[26:35, 44:48] = 255
    assert brightness(grey, LIGHTS)[0] == pytest.approx((4 * 38.2 + 5 * 0.05) / 9, abs=0.01)


def test_brightness_leaves_out_cells_without_data_and_says_nothing_when_most_are_missing():
    grey = np.full((64, 96), 166, np.uint8)
    grey[26:35, 44:48] = 0
    assert brightness(grey, LIGHTS)[0] == pytest.approx(9.9)
    grey[26:35, 44:49] = 0
    assert np.isnan(brightness(grey, LIGHTS)[0])


def test_a_town_is_seen_when_half_of_its_box_is():
    share = np.array([[1.0, 0.3], [0.5, 0.15], [0.49, 0.14], [0.0, 0.0]])
    assert well_seen(share).tolist() == [[True, True], [True, True], [False, False], [False, False]]


def test_a_place_that_never_came_out_of_the_clouds_is_not_seen():
    assert not well_seen(np.array([[0.05], [0.0], [0.04]])).any()


def test_the_middle_leaves_out_cells_without_a_look():
    looks = np.array([[0, 0, 41], [96, 0, 0], [24, 0, 33], [255, 0, 0]], np.uint8)
    value, number = middle(looks[:, None, :])
    assert number.tolist() == [[3, 0, 2]]
    assert value[0, 0] == 96
    assert value[0, 1] == 0
    assert light(value[0, 2]) == pytest.approx((light(33) + light(41)) / 2, abs=0.05)


def test_the_middle_of_two_looks_is_taken_in_light():
    value, _ = middle(np.array([[[7]], [[255]]], np.uint8))
    assert light(value[0, 0]) == pytest.approx(19.1, abs=0.5)


def test_a_year_holds_the_slice_the_brightness_and_what_was_seen_of_every_week(tmp_path):
    cloudy = weeks(2013)[20:30]
    year, _ = run(tmp_path, Nasa(level=5.0, cloudy=cloudy))
    assert year["nights"].astype(object).tolist() == weeks(2013)
    assert np.array_equal(year["lights"], LIGHTS)
    assert year["slices"].shape == (53, 2, 48)
    assert light(year["slices"]) == pytest.approx(np.full((53, 2, 48), 5.0), abs=0.1)
    assert year["light"] == pytest.approx(np.full((53, 2), 5.0), abs=0.1)
    assert np.array_equal(np.flatnonzero(~year["seen"][:, 0]), np.arange(20, 30))


def test_the_yearly_picture_uses_the_clear_weeks_and_counts_them(tmp_path):
    cloudy = weeks(2013)[::2]
    year, picture = run(tmp_path, Nasa(level=2.0, levels=dict.fromkeys(cloudy, 30.0), cloudy=cloudy))
    assert picture.shape == (64, 96)
    assert light(picture) == pytest.approx(np.full((64, 96), 2.0), abs=0.1)
    assert year["looks"].shape == (4, 6)
    assert (year["looks"] == 26).all()


def test_clouds_over_the_north_hide_the_north_only(tmp_path):
    year, picture = run(tmp_path, Nasa(pattern=PATTERN, cloudy_rows=36))
    assert year["seen"].any(axis=0).tolist() == [False, True]
    assert (picture[:36] == 0).all()
    assert np.array_equal(picture[36:], to_grey(light(PATTERN[36:])))
    assert (year["looks"][:2] == 0).all() and (year["looks"][3] > 30).all()


def test_an_empty_picture_is_a_week_that_was_not_seen(tmp_path):
    lost = weeks(2013)[3]
    year, picture = run(tmp_path, Nasa(level=5.0, empty=[lost]))
    assert not year["seen"][3].any() and year["seen"][4].all()
    assert np.isnan(year["light"][3]).all()
    assert (year["slices"][3] == 0).all()
    assert light(picture) == pytest.approx(np.full((64, 96), 5.0), abs=0.1)


def test_a_download_that_fails_stops_the_year_and_the_next_start_finishes_it(tmp_path):
    with pytest.raises(NoPicture, match="503"):
        run(tmp_path, Nasa(broken=[weeks(2013)[30]]))
    assert not list((tmp_path / "history").glob("2013.*"))
    whole, _ = run(tmp_path, Nasa())
    assert whole["seen"].all()


def test_a_short_failure_of_the_server_does_not_stop_a_year(tmp_path):
    nasa = Nasa()
    run(tmp_path, nasa)
    assert min(nasa.patience) >= 120, "a year that breaks off on a rented machine starts from zero"


def test_a_finished_year_is_not_done_again_unless_the_lights_have_changed(tmp_path):
    run(tmp_path, Nasa())
    again = Nasa()
    run(tmp_path, again)
    assert again.asked == []
    moved = LIGHTS.copy()
    moved[:, 1] += 1
    year, _ = run(tmp_path, again, lights=moved)
    assert len(again.asked) == 2 * 53
    assert np.array_equal(year["lights"], moved)


def test_a_break_while_writing_leaves_no_half_file(tmp_path, monkeypatch):
    def break_off(file, **_):
        file.write(b"half")
        raise KeyboardInterrupt

    monkeypatch.setattr(np, "savez_compressed", break_off)
    with pytest.raises(KeyboardInterrupt):
        run(tmp_path, Nasa())
    assert not (tmp_path / "history" / "2013.npz").exists()
    monkeypatch.undo()
    assert run(tmp_path, Nasa())[0]["seen"].all()


def test_the_size_of_the_strips_changes_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(history, "STRIP", 16)
    _, picture = run(tmp_path, Nasa(pattern=PATTERN), year=2012)
    assert np.array_equal(picture, to_grey(light(PATTERN)))


def test_the_lights_come_from_the_towns_and_from_the_places_far_from_any_town(tmp_path):
    towns = {"lights": [{"id": 1, "x": 10, "y": 20, "name": "A"}, {"id": 2, "x": 30, "y": 40, "name": "B"}]}
    (tmp_path / "towns.json").write_text(json.dumps(towns))
    assert lights_of(tmp_path).tolist() == [[1, 10, 20], [2, 30, 40]]
    (tmp_path / "lights.json").write_text(json.dumps({"lights": [{"id": 9001, "x": 50, "y": 60}]}))
    assert lights_of(tmp_path).tolist() == [[1, 10, 20], [2, 30, 40], [9001, 50, 60]]
    (tmp_path / "lights.json").write_text(json.dumps({"lights": [{"id": 2, "x": 50, "y": 60}]}))
    with pytest.raises(ValueError, match="number 2"):
        lights_of(tmp_path)
    (tmp_path / "lights.json").unlink()
    (tmp_path / "known.json").write_text(json.dumps({"lights": [{"id": 9002, "x": 70, "y": 80}]}))
    assert lights_of(tmp_path).tolist() == [[1, 10, 20], [2, 30, 40], [9002, 70, 80]]
