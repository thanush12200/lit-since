import io
import json
import os
from datetime import UTC, date, datetime

import numpy as np
import pytest
import requests
from PIL import Image, ImageFile

from pipeline import lastnight
from pipeline.lastnight import Frame, jpeg, last_night, main, satellites, save
from pipeline.passes import SPACING, away_from_end, away_from_seam, seam
from pipeline.pictures import light, to_grey

FULL_MOON, NEW_MOON = date(2026, 12, 25), date(2026, 12, 9)
PHONE = Frame("phone", lastnight.PHONE.box, 120, 260, date=(6, 200), text=12, clock=(70, 100))
MAC = Frame("mac", lastnight.MAC.box, 160, 100, date=(6, 60), text=12)


def scale(night):
    """NASA's rule of an invented night: the light behind every grey."""
    return (0.02 + np.arange(256) / 255) ** 2 * (30 if night == FULL_MOON else 1.2)


class Nasa:
    """An invented Earth: towns in the south, bright and cold cloud in the north-east, moonlight or none."""

    def __init__(self):
        self.asked = []
        self.empty = {}  # part of "layer night": which part of the picture has no data
        self.white = {}  # which part is as bright as possible
        self.clear = {}  # and which part of a cloud the mask calls clear
        self.green = 0  # and with which green. NASA is sure when it is 0
        self.cold = 40  # the red in which NASA paints the heat of the cloud
        self.frost = []  # nights on which the ground is twenty degrees colder

    def get(self, url, params, timeout):
        layer, night = params["LAYERS"], date.fromisoformat(params["TIME"])
        self.asked.append((layer, night))
        red, green, alpha = self.picture(layer, night, params["HEIGHT"], params["WIDTH"])
        alpha = np.full(red.shape, 255, np.uint8) if alpha is None else alpha
        for name, part in self.white.items():
            if name in f"{layer} {night}":
                red[part] = 255
        for name, part in self.clear.items():
            if name in f"{layer} {night}":
                green[part] = self.green
        for name, part in self.empty.items():
            if name in f"{layer} {night}":
                alpha[part] = red[part] = green[part] = 0
        file = io.BytesIO()
        Image.fromarray(np.dstack([red, green, green, alpha]).astype(np.uint8), "RGBA").save(file, "PNG")
        reply = requests.Response()
        reply.status_code, reply._content = 200, file.getvalue()
        return reply

    def picture(self, layer, night, height, width):
        row, column = np.indices((height, width)) / [[[height]], [[width]]]
        cloud = (row < 0.6) & (column > 0.5)
        town = (row > 0.65) & (np.floor(row * 65) % 4 == 0) & (np.floor(column * 60) % 4 == 0)
        if "Corrected" in layer:
            return to_grey(0.05 + 20 * town), to_grey(0.05 + 20 * town), None
        if "Clear_Sky" in layer:
            return 0 * row, 247 * cloud, None
        if "Brightness_Temp" in layer:
            return np.where(cloud, self.cold, 190 if night in self.frost else 220), 0 * row, None
        moon = 6 if night == FULL_MOON else 0.1
        there = moon * (1 + 2 * cloud * (night == FULL_MOON)) + 16 * town * ~cloud
        grey = np.clip(np.searchsorted(scale(night), there), 1, 255)
        if "At_Sensor" in layer or params_are_a_sample(height, width):
            grey = np.random.default_rng(3).integers(1, 256, (height, width))
        return (to_grey(scale(night)[grey]), 0 * row, None) if "At_Sensor" in layer else (grey, 0 * row, None)


def params_are_a_sample(height, width):
    return (width, height) == lastnight.SAMPLE


@pytest.fixture
def nasa(monkeypatch, tmp_path):
    monkeypatch.setenv("LIT_WORK", str(tmp_path / "work"))
    monkeypatch.setenv("LIT_SITE", str(tmp_path / "site"))
    monkeypatch.setattr(lastnight, "FRAMES", (PHONE, MAC))
    server = Nasa()
    monkeypatch.setattr(requests, "get", server.get)
    return server


@pytest.fixture
def folder(tmp_path):
    return tmp_path / "site" / "wallpaper"


def picture(folder, name="phone.jpg"):
    return np.asarray(Image.open(folder / name)).astype(int)


def forget_downloads(folder):
    for file in folder.parents[1].glob("work/lastnight/*.png"):
        file.unlink()


def facts(folder):
    return json.loads((folder / "last-night.json").read_text())


def amber(cells):
    return (cells[..., 0] > 90) & (cells[..., 0] - cells[..., 2] > 40)


def test_one_command_writes_the_two_pictures_a_small_copy_and_the_facts(nasa, folder):
    assert main(["--night", "2026-12-25"]) == 0
    assert sorted(file.name for file in folder.iterdir()) == ["last-night.json", "mac.jpg", "phone.jpg", "small.jpg"]
    assert picture(folder).shape == (260, 120, 3)
    assert picture(folder, "mac.jpg").shape == (100, 160, 3)
    assert picture(folder, "small.jpg").shape[1] == 780
    known = facts(folder)
    assert (known["night"], known["morning"]) == ("2026-12-25", "2026-12-26")
    assert known["satellites"] == ["NOAA20", "NOAA21"]
    assert known["moon"] > 0.9
    assert known["moonlit"] is True
    assert known["files"] == ["phone.jpg", "small.jpg", "mac.jpg"]


@pytest.mark.parametrize("night", [FULL_MOON, NEW_MOON])
def test_towns_are_amber_and_clouds_are_grey_with_and_without_the_moon(nasa, folder, night):
    assert main(["--night", str(night)]) == 0
    south, clouds, sea = picture(folder)[170:], picture(folder)[105:140, 75:115], picture(folder)[105:140, 5:45]
    assert amber(south).mean() > 0.02
    assert not amber(clouds).any()
    assert not amber(sea).any()
    assert clouds.mean() > sea.mean() + 100  # bright enough to say that something hides the towns there


def test_the_share_under_cloud_counts_the_lit_land_only(nasa, folder):
    main(["--night", "2026-12-25"])
    assert facts(folder)["cloud"] == 0  # all invented towns are in the clear south


def test_the_two_newest_satellites_are_asked_and_the_one_with_a_cloud_mask_leads():
    assert satellites(date(2026, 12, 25)) == ["NOAA20", "NOAA21"]
    assert satellites(date(2026, 10, 28)) == ["NOAA20", "NOAA21"]  # three were working that night
    assert satellites(date(2025, 10, 29)) == ["NOAA20", "SNPP"]


def test_one_missing_satellite_is_replaced_by_the_other_one(nasa, folder):
    nasa.empty["NOAA21_DayNightBand 2026"] = slice(None)
    assert main(["--night", "2026-12-25"]) == 0
    assert facts(folder)["satellites"] == ["NOAA20"]
    assert amber(picture(folder)[170:]).mean() > 0.02


def test_when_both_are_missing_the_old_picture_stays_and_the_exit_code_says_so(nasa, folder, capsys):
    main(["--night", "2026-12-09"])
    before = {file.name: file.read_bytes() for file in folder.iterdir()}
    nasa.empty["_DayNightBand 2026-12-25"] = slice(None)
    assert main(["--night", "2026-12-25"]) == lastnight.OLD_PICTURE != 0
    assert {file.name: file.read_bytes() for file in folder.iterdir()} == before
    assert "2026-12-25" in capsys.readouterr().err


@pytest.mark.parametrize("night", [FULL_MOON, NEW_MOON])
def test_what_one_satellite_has_not_sent_yet_is_taken_from_the_other(nasa, folder, night):
    main(["--night", str(night)])
    complete = picture(folder)
    for layer in ("DayNightBand", "Brightness_Temp_BandI5_Night"):
        larger = 2 if layer == "DayNightBand" else 1
        nasa.empty[f"NOAA20_{layer} {night}"] = (slice(None), slice(None, 20 * larger))
        nasa.empty[f"NOAA21_{layer} {night}"] = (slice(None), slice(-20 * larger, None))
    forget_downloads(folder)
    assert main(["--night", str(night)]) == 0
    assert facts(folder)["satellites"] == ["NOAA20", "NOAA21"]
    assert np.abs(picture(folder) - complete).max() < 12  # the same scene, but for the noise of a JPEG


def test_a_small_hole_in_both_pictures_looks_like_its_surroundings(nasa, folder):
    main(["--night", "2026-12-25"])
    complete = picture(folder)
    nasa.empty["_DayNightBand 2026-12-25"] = (slice(200, 216), slice(180, 196))  # in the cloud, below 1 percent
    forget_downloads(folder)
    assert main(["--night", "2026-12-25"]) == 0
    assert np.abs(picture(folder) - complete).max() < 20


@pytest.mark.parametrize("wrong", ["2026-12-09", "2026-12-08"])
def test_a_cloud_of_a_moonless_night_has_no_hole_where_the_mask_has_called_it_clear(wrong, nasa, folder):
    nasa.cold = 170  # 254 K, as over the mountains in winter
    main(["--night", "2026-12-09"])
    complete = picture(folder)
    assert complete[115:145, 80:115].mean() > complete[115:145, 5:40].mean() + 30
    nasa.clear[f"Clear_Sky_Confidence_Night {wrong}"] = (slice(115, 145), slice(80, 115))
    forget_downloads(folder)
    assert main(["--night", "2026-12-09"]) == 0
    assert np.abs(picture(folder) - complete).max() < 12


def test_a_cold_cloud_is_not_taken_for_the_ground_where_the_mask_is_not_sure(nasa, folder):
    nasa.cold = 170
    main(["--night", "2026-12-09"])
    complete = picture(folder)
    nasa.clear["Clear_Sky_Confidence_Night"], nasa.green = (slice(115, 145), slice(80, 115)), 50  # on all nights
    forget_downloads(folder)
    assert main(["--night", "2026-12-09"]) == 0
    assert np.abs(picture(folder) - complete).max() < 12


def test_a_single_cell_without_heat_does_not_mix_the_storms_of_both_satellites(nasa, folder):
    nasa.white["NOAA21_Brightness_Temp_BandI5_Night 2026-12-09"] = slice(None)  # an hour later the storm is gone
    main(["--night", "2026-12-09"])
    usual = picture(folder)
    nasa.empty["NOAA20_Brightness_Temp_BandI5_Night 2026-12-09"] = slice(120, 121), slice(90, 91)
    forget_downloads(folder)
    main(["--night", "2026-12-09"])
    assert np.abs(picture(folder) - usual).max() < 5


def test_the_white_cells_at_the_edge_of_the_data_are_not_drawn(nasa, folder):
    main(["--night", "2026-12-25"])
    complete = picture(folder)
    nasa.empty["NOAA20_DayNightBand 2026-12-25"] = (slice(None), slice(None, 60))
    nasa.white["NOAA20_DayNightBand 2026-12-25"] = (slice(None), slice(60, 66))
    forget_downloads(folder)
    assert main(["--night", "2026-12-25"]) == 0
    assert np.abs(picture(folder) - complete)[:, 25:40].max() < 20


def test_a_june_night_that_is_too_bright_north_of_50_degrees_is_complete(nasa, monkeypatch, tmp_path):
    north = int(np.argmax(PHONE.places()[0][:, 0] < 50))
    nasa.empty["NOAA20_DayNightBand 2026-06-14"] = slice(None, 2 * north)
    nasa.empty["SNPP_DayNightBand 2026-06-14"] = slice(None)
    monkeypatch.setattr(lastnight, "FRAMES", (PHONE,))
    assert main(["--night", "2026-06-14"]) == 0
    assert (tmp_path / "work" / "lastnight" / "VIIRS_NOAA20_DayNightBand_2026-06-14_phone-240x520.png").exists()


def test_an_incomplete_picture_is_not_kept_but_asked_again(nasa, folder):
    nasa.empty["_DayNightBand 2026-12-25"] = (slice(None), slice(None, 100))
    assert main(["--night", "2026-12-25"]) == lastnight.OLD_PICTURE
    assert not folder.exists()
    nasa.empty.clear()
    assert main(["--night", "2026-12-25"]) == 0


def test_a_complete_picture_is_not_downloaded_twice(nasa):
    main(["--night", "2026-12-25"])
    first = len(nasa.asked)
    main(["--night", "2026-12-25"])
    assert len(nasa.asked) == first


@pytest.mark.parametrize(("other", "drawn"), [(20, True), (0.2, False), (np.nan, False)])
def test_a_light_that_no_map_knows_is_drawn_only_when_both_satellites_saw_it(other, drawn):
    nothing, dark = np.zeros((PHONE.height, PHONE.width), np.float32), np.full(256, 0.2, np.float32)
    first, second = nothing + 0.2, nothing + 0.2
    first[150, 60], second[150, 60] = 20, other
    photo = lastnight.photograph(PHONE, NEW_MOON, dark, {"NOAA20": first, "NOAA21": second}, nothing, {}, None)
    assert amber(photo[145:155, 55:65].astype(int)).any() == drawn


def test_a_town_below_a_cloud_is_drawn_when_the_other_satellite_saw_it():
    row, column = np.indices((PHONE.height, PHONE.width))
    known = (20 * ((row % 8 == 0) & (column % 8 == 0))).astype(np.float32)
    clear, cloud = 1 + 0.8 * known, np.full_like(known, 9)

    def towns_in_the_photo(first, second):
        moon = np.full(256, 1.5, np.float32)
        photo = lastnight.photograph(PHONE, FULL_MOON, moon, {"NOAA20": first, "NOAA21": second}, known, {}, None)
        return np.count_nonzero(photo[known > 0][:, 0] > 150)

    both = towns_in_the_photo(clear, clear)
    assert both > 200
    assert towns_in_the_photo(cloud, cloud) < 10  # only the letters of the date
    assert towns_in_the_photo(cloud, clear) > 0.8 * both
    assert towns_in_the_photo(clear, cloud) > 0.8 * both


def test_a_town_at_the_seam_of_a_satellite_is_drawn_only_when_the_other_one_saw_it():
    row, column = np.indices((PHONE.height, PHONE.width))
    known = (20 * ((row % 8 == 0) & (column % 8 == 0))).astype(np.float32)
    seen = {"NOAA20": 1 + 0.8 * known, "NOAA21": np.ones_like(known)}
    photo = lastnight.photograph(PHONE, FULL_MOON, np.full(256, 1.5, np.float32), seen, known, {}, None)
    town = (known > 0) & (row > PHONE.clock[1])
    away, drawn = away_from_seam("NOAA20", FULL_MOON, *PHONE.places()), photo[..., 0] > 150
    assert drawn[town & (away < 0.5)].mean() < 0.1  # the light jumps there, and a jump looks like a town
    assert drawn[town & (away > 3)].mean() > 0.9


def strip(south, rows=200):
    """As wide as the phone and as fine, but only a few rows."""
    west, _, east, _ = lastnight.PHONE.box
    return Frame("strip", (west, south, east, south + (east - west) * rows / 1170), 1170, rows, date=(5, rows - 50), text=12)


def moonlit_sea(frame, night, first, second):
    """The brightness of a photo in which two satellites saw nothing but moonlight."""
    seen = {"NOAA20": first.astype(np.float32), "NOAA21": second.astype(np.float32)}
    nothing, rule = np.zeros((frame.height, frame.width), np.float32), np.full(256, 6, np.float32)
    return lastnight.photograph(frame, night, rule, seen, nothing, {}, None)[..., 0].astype(int)


def test_the_edge_of_a_pass_cannot_be_seen_on_a_moonlit_sea():
    sea, night = strip(1_000_000), date(2026, 12, 26)
    lat, lon = sea.places()
    edge = seam("NOAA20", night, lat)
    edge += SPACING * np.round((83 - edge) / SPACING)  # the seam nearest to the middle of the picture
    row = moonlit_sea(sea, night, np.where(lon < edge, 12, 6), np.full((200, 1170), 9))[20]
    there = int(np.argmin(np.abs(lon[0] - edge[20])))
    whole = row[there - 400] - row[there + 400]
    assert whole > 20
    assert max(row[at] - row[at + 100] for at in range(there - 400, there + 300)) < 0.5 * whole


def test_clouds_that_moved_between_the_two_satellites_are_drawn_once():
    sea, night = strip(1_000_000), date(2026, 12, 26)
    far = np.minimum(*(away_from_seam(one, night, *sea.places())[20] for one in ("NOAA20", "NOAA21"))) > 3
    clouds = np.arange(1170) % 40 < 10
    first, second = (np.tile(6 + 14.0 * a, (200, 1)) for a in (clouds, np.roll(clouds, 20)))
    row = moonlit_sea(sea, night, first, second)[20]
    assert row[far & clouds].min() > 100
    assert row[far & ~clouds].max() < 60


@pytest.mark.parametrize("last", ["NOAA20", "NOAA21"])
def test_the_edge_of_what_a_satellite_has_sent_cannot_be_seen_on_a_moonlit_sea(last):
    sea, night = strip(1_000_000), date(2026, 12, 26)
    column = int(np.argmax(np.minimum(*(away_from_seam(one, night, *sea.places())[20] for one in ("NOAA20", "NOAA21")))))
    part, whole = np.full((200, 1170), 12.0), np.full((200, 1170), 6)
    part[:, :column] = np.nan
    row = moonlit_sea(sea, night, *((part, whole) if last == "NOAA20" else (whole, part)))[20, column - 100 : column + 200]
    assert np.ptp(row) > 30
    assert np.abs(row[10:] - row[:-10]).max() < 0.3 * np.ptp(row)


def test_the_line_where_a_strip_ends_in_june_cannot_be_seen():
    """The next strip begins there. The other satellite has its own lines somewhere else."""
    north, night = strip(5_500_000, 620), date(2026, 6, 29)
    ends = away_from_end("NOAA20", night, *north.places())
    line = np.where(ends.min(axis=0) < 0.1, np.argmin(ends, axis=0), 0)
    assert 300 < line[900] < 400
    first = np.where(np.arange(620)[:, None] > line, 12, 6)
    column = moonlit_sea(north, night, first, np.full((620, 1170), 9))[line[900] - 200 : line[900] + 200, 900]
    assert np.ptp(column) > 30
    assert np.abs(column[10:] - column[:-10]).max() < 0.3 * np.ptp(column)


def edges(photo):
    """How many cells differ much from those eight cells further on."""
    whole = np.ptp(photo)
    assert whole > 30
    return sum(np.count_nonzero(np.abs(a[8:] - a[:-8]) > 0.25 * whole) for a in (photo, photo.T))


def north_in_july():
    """Where the seam of NOAA-20 crosses the line at which the strip of NOAA-21 ends."""
    frame, night = strip(5_500_000, 620), date(2026, 7, 14)
    lat, lon = frame.places()
    east = (lon - seam("NOAA20", night, lat)) % SPACING / SPACING  # it jumps from 1 to 0 at the seam
    assert away_from_end("NOAA21", night, lat, lon)[(east < 0.01) & (lon < 72)].min() < 0.1
    return frame, night, east.astype(np.float32)


def test_where_the_lines_of_both_satellites_cross_the_photo_shows_neither():
    frame, night, east = north_in_july()
    ends = away_from_end("NOAA21", night, *frame.places())
    second = 9 + 3 * np.exp(-ends / 3) * np.where(np.gradient(ends, axis=0) < 0, 1, -1)  # brighter north of the line
    photo = moonlit_sea(frame, night, 12 - 6 * east, second)[:540, 5:-5]
    assert edges(photo) < 2000  # 4990 when only the lines of the first satellite count


def test_the_seam_of_the_heat_cannot_be_seen_where_the_light_of_the_other_satellite_ends():
    frame, night, east = north_in_july()
    heat = {"NOAA20": 240 + 30 * east, "NOAA21": np.full_like(east, 255)}
    nothing, dark = np.zeros_like(east), np.full(256, 0.25, np.float32)
    seen = {"NOAA20": nothing, "NOAA21": nothing}
    photo = lastnight.photograph(frame, night, dark, seen, nothing, heat, nothing + 290)[:540, 5:-5, 0].astype(int)
    assert photo.min() > 50
    assert np.abs(photo[:, 8:] - photo[:, :-8]).max() < 10


def test_towns_are_drawn_at_a_seam_where_only_that_satellite_has_been():
    row, column = np.indices((PHONE.height, PHONE.width))
    known = (20 * ((row % 8 == 0) & (column % 8 == 0))).astype(np.float32)
    away = away_from_seam("NOAA21", FULL_MOON, *PHONE.places())
    seen = {"NOAA20": np.where(away < 6, np.nan, 1 + 0.8 * known), "NOAA21": 1 + 0.8 * known}
    photo = lastnight.photograph(PHONE, FULL_MOON, np.full(256, 1.5, np.float32), seen, known, {}, None)
    town = (known > 0) & (row > PHONE.clock[1]) & (row < PHONE.date[1]) & (away < 0.4)
    assert np.count_nonzero(town) > 5
    assert np.all(photo[town][:, 0] > 150)


def test_own_downloads_are_removed_after_three_days(nasa, tmp_path):
    assert main(["--night", "2026-12-25"]) == 0
    kept = sorted((tmp_path / "work" / "lastnight").glob("*.png"))
    os.utime(kept[0], (0, 0))
    (kept[0].parent / "gone.png").symlink_to("nowhere")  # as if another run had just removed the file
    main(["--night", "2026-12-25"])
    assert [file for file in sorted(kept[0].parent.glob("*.png")) if file.exists()] == kept[1:]


def test_known_lights_come_from_the_newest_complete_night_without_a_bright_moon(nasa, folder):
    nasa.empty["Corrected_DayNightBand_Radiance 2026-12-18"] = slice(None)
    main(["--night", "2026-12-25"])
    assert facts(folder)["known"] == "2026-12-17"
    assert not [night for layer, night in nasa.asked if "Corrected" in layer and night > date(2026, 12, 18)]


def test_heat_pictures_are_only_asked_for_when_the_moon_does_not_show_the_clouds(nasa):
    main(["--night", "2026-12-25"])
    assert not [layer for layer, _ in nasa.asked if "Brightness_Temp" in layer]
    main(["--night", "2026-12-09"])
    assert [layer for layer, _ in nasa.asked if "Brightness_Temp" in layer]


@pytest.mark.parametrize("missing", ["Brightness_Temp_BandI5_Night 2026-12-09", "Clear_Sky_Confidence_Night"])
def test_without_moonlight_the_photo_waits_for_what_shows_the_clouds(nasa, folder, missing):
    nasa.empty[missing] = slice(None)
    assert main(["--night", "2026-12-09"]) == lastnight.OLD_PICTURE  # else dark towns under a sky that looks clear
    assert not folder.exists()


def test_the_heat_of_one_satellite_is_enough(nasa, folder):
    nasa.empty["NOAA20_Brightness_Temp_BandI5_Night 2026-12-09"] = slice(None)
    assert main(["--night", "2026-12-09"]) == 0
    assert picture(folder)[105:140, 75:115].mean() > picture(folder)[105:140, 5:45].mean() + 40


def test_the_photo_waits_only_once_for_each_picture_of_an_earlier_night(nasa, folder, monkeypatch):
    """A server that hangs costs two minutes each time, and there are 24 of them. The phone looks at 06:45."""
    answer, earlier = nasa.get, []

    def get(url, params, timeout):
        layer, night = params["LAYERS"], date.fromisoformat(params["TIME"])
        if night < NEW_MOON and ("Brightness_Temp" in layer or "Clear_Sky" in layer):
            earlier.append((layer, night, params["WIDTH"]))
            raise requests.ReadTimeout
        return answer(url, params, timeout)

    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    assert main(["--night", "2026-12-09"]) == 0
    assert picture(folder)[105:140, 75:115].mean() > picture(folder)[105:140, 5:45].mean() + 40
    assert len(earlier) == len(set(earlier)) == 24


def test_when_the_first_satellite_has_been_silent_for_weeks_the_clouds_are_still_drawn(nasa, folder):
    for layer in (lastnight.QUICK, lastnight.REAL, lastnight.HEAT, lastnight.MASK, lastnight.CORRECTED):
        nasa.empty[f"{layer.format('NOAA20')} 2026-12"] = slice(None)
    assert main(["--night", "2026-12-09"]) == 0
    assert facts(folder)["satellites"] == ["NOAA21"]
    assert facts(folder)["cloud"] is None
    assert picture(folder)[105:140, 75:115].mean() > picture(folder)[105:140, 5:45].mean() + 40


@pytest.mark.parametrize("missing", [slice(None), slice(None, 130)], ids=["all", "half"])
def test_without_a_cloud_mask_the_share_is_unknown_and_the_ground_comes_from_the_night_before(nasa, folder, missing):
    nasa.empty["Clear_Sky_Confidence_Night 2026-12-09"] = missing
    assert main(["--night", "2026-12-09"]) == 0
    assert facts(folder)["cloud"] is None
    assert picture(folder)[105:140, 75:115].mean() > picture(folder)[105:140, 5:45].mean() + 40


def test_without_a_cloud_mask_the_first_cold_nights_of_winter_are_not_taken_for_cloud(nasa, folder):
    nasa.empty["Clear_Sky_Confidence_Night 2026-12-09"] = slice(None)
    main(["--night", "2026-12-09"])
    usual = picture(folder)
    nasa.frost = [date(2026, 12, 8), date(2026, 12, 9)]
    forget_downloads(folder)
    assert main(["--night", "2026-12-09"]) == 0
    assert np.abs(picture(folder) - usual)[105:140, 5:45].max() < 5


def test_the_rule_of_the_greys_can_come_from_the_other_satellite(nasa, folder):
    nasa.empty["NOAA20_DayNightBand_At_Sensor"] = slice(None)
    assert main(["--night", "2026-12-25"]) == 0
    assert facts(folder)["moonlit"] is True


def test_the_last_night_is_that_of_yesterday_evening_in_india():
    assert last_night(datetime(2026, 12, 26, 1, 0, tzinfo=UTC)) == date(2026, 12, 25)  # 6:30 in India
    assert last_night(datetime(2026, 12, 25, 19, 0, tzinfo=UTC)) == date(2026, 12, 25)  # 0:30 in India


def test_a_picture_with_much_detail_still_fits_the_limit():
    noise = np.random.default_rng(1).integers(0, 255, (1200, 900, 3), np.uint8)
    assert len(jpeg(noise, 900_000)) <= 900_000


def test_a_jpeg_leaves_the_settings_of_pillow_as_they_were():
    """With a larger buffer, reading a picture of India would need hundreds of megabytes more."""
    before = ImageFile.MAXBLOCK
    jpeg(np.zeros((900, 900, 3), np.uint8))
    assert before == ImageFile.MAXBLOCK


def test_files_appear_only_when_all_of_them_are_complete(tmp_path, monkeypatch):
    save({"a.jpg": b"old a", "b.jpg": b"old b"}, tmp_path)
    write = type(tmp_path).write_bytes

    def full_disk(file, content):
        if content == b"new b":
            raise OSError("no space left")
        return write(file, content)

    monkeypatch.setattr(type(tmp_path), "write_bytes", full_disk)
    with pytest.raises(OSError, match="no space"):
        save({"a.jpg": b"new a", "b.jpg": b"new b"}, tmp_path)
    assert {file.name: file.read_bytes() for file in tmp_path.iterdir()} == {"a.jpg": b"old a", "b.jpg": b"old b"}


def test_the_frames_show_what_the_lock_screens_need():
    assert (lastnight.PHONE.width, lastnight.PHONE.height) == (1170, 2532)
    assert (lastnight.MAC.width, lastnight.MAC.height) == (2560, 1600)
    for frame in (lastnight.PHONE, lastnight.MAC):
        west, south, east, north = frame.box
        assert (east - west) / (north - south) == pytest.approx(frame.width / frame.height, rel=1e-3)
        lat, lon = frame.places()
        column, row = frame.date
        assert 5 < lat[row, 0] < 12  # the sea west of Kerala
        assert lon[0, column] < 72


def test_light_of_the_sample_is_read_with_nasas_own_table():
    assert light(to_grey(6.0)) == pytest.approx(6, rel=0.05)
