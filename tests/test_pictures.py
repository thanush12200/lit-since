import fcntl
import io
import tempfile
import threading
import time
import tracemalloc
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pytest
import requests
from PIL import Image

from pipeline import pictures
from pipeline.pictures import CAP, CELL, INDIA, NoAnswer, NoPicture, Window, ask, fetch, fresh, light, to_grey


def png(grey):
    file = io.BytesIO()
    Image.fromarray(np.asarray(grey, np.uint8)).convert("RGBA").save(file, "PNG")
    return file.getvalue()


class Server:
    """Answers like NASA's map server and remembers what it was asked."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.asked = []
        self.addresses = []

    def get(self, url, params, timeout):
        self.asked.append(params)
        self.addresses.append(url)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        reply = requests.Response()
        reply.status_code, reply._content = answer
        return reply


SMALL = Window(56320, 11776, 4, 3)
TOWN = np.array([[7, 13, 19, 24], [7, 96, 255, 24], [7, 13, 19, 24]], np.uint8)


def test_light_grows_with_every_grey_step_of_nasas_table():
    steps = [g for g in range(256) if not np.isnan(light(g))]
    assert len(steps) == 180
    assert np.all(np.diff([float(light(g)) for g in steps]) > 0)


def test_light_is_the_middle_of_the_step_and_stops_at_the_cap():
    assert light(96) == pytest.approx(2.95)
    assert light(166) == pytest.approx(9.9)
    assert light(255) == pytest.approx(CAP) == pytest.approx(38.2)


def test_grey_zero_is_no_data_and_not_darkness():
    assert np.isnan(light(0))
    assert light(7) == pytest.approx(0.05)


def test_light_can_be_stored_as_grey_again():
    steps = np.array([g for g in range(256) if not np.isnan(light(g))], np.uint8)
    assert np.array_equal(to_grey(light(steps)), steps)
    assert np.array_equal(to_grey(np.array([np.nan, 0.0, 500.0])), [0, 7, 255])


def test_the_india_window_covers_the_country_on_nasas_own_grid():
    assert (INDIA.west, INDIA.north, INDIA.east, INDIA.south) == (67.5, 38.25, 99.0, 4.5)
    assert CELL == 2.25 / 512


def test_a_place_is_found_in_the_window_and_back():
    x, y = INDIA.cell(15.2695, 76.3871)
    lat, lon = INDIA.place(x, y)
    assert abs(lat - 15.2695) <= CELL / 2 and abs(lon - 76.3871) <= CELL / 2


def test_a_window_around_a_place_has_the_place_in_its_middle():
    window = Window.around(15.2695, 76.3871, 40)
    assert (window.width, window.height) == (81, 81)
    assert window.cell(15.2695, 76.3871) == (40, 40)


def test_fetch_asks_for_exactly_nasas_cells():
    server = Server((200, png(TOWN)))
    grey = fetch("SNPP", date(2026, 2, 17), SMALL, session=server)
    assert np.array_equal(grey, TOWN)
    asked = server.asked[0]
    assert asked["LAYERS"] == "VIIRS_SNPP_GapFilled_BRDF_Corrected_DayNightBand_Radiance"
    assert asked["TIME"] == "2026-02-17"
    west, south, east, north = map(float, asked["BBOX"].split(","))
    assert (west, north) == (67.5, 38.25)
    assert ((east - west) / asked["WIDTH"], (north - south) / asked["HEIGHT"]) == (CELL, CELL)


def test_an_empty_picture_is_refused_although_the_server_says_ok():
    empty = png(np.zeros((3, 4)))
    with pytest.raises(NoPicture, match="empty"):
        fetch("SNPP", date(2019, 5, 10), SMALL, session=Server((200, empty)))


def test_a_failed_download_is_not_the_same_as_a_night_without_a_picture():
    """A night that looks empty because the server was down for a minute would be left out for ever."""
    with pytest.raises(NoAnswer):
        fetch("SNPP", date(2019, 5, 10), SMALL, session=Server((503, b"busy")), tries=1)
    with pytest.raises(NoPicture) as empty:
        fetch("SNPP", date(2019, 5, 10), SMALL, session=Server((200, png(np.zeros((3, 4))))))
    assert not isinstance(empty.value, NoAnswer)


def test_a_damaged_download_is_fetched_again(tmp_path):
    night, folder = date(2026, 2, 17), tmp_path / "nasa"
    fetch("SNPP", night, SMALL, session=Server((200, png(TOWN))), folder=folder)
    [kept] = folder.iterdir()
    for damaged in (b"", kept.read_bytes()[:60]):
        kept.write_bytes(damaged)
        assert np.array_equal(fetch("SNPP", night, SMALL, session=Server((200, png(TOWN))), folder=folder), TOWN)
        assert kept.read_bytes() == png(TOWN)


def test_a_half_empty_picture_is_kept_because_zero_already_means_no_data():
    half = TOWN.copy()
    half[0] = 0
    assert np.array_equal(fetch("SNPP", date(2016, 12, 10), SMALL, session=Server((200, png(half)))), half)


def test_fetch_tries_again_after_an_error_a_cut_off_file_or_a_wrong_size():
    whole = png(TOWN)
    server = Server(
        requests.ConnectionError("gone"),
        (503, b"busy"),
        (200, whole[:60]),
        (200, png(TOWN[:2])),
        (200, whole),
    )
    assert np.array_equal(fetch("SNPP", date(2026, 2, 17), SMALL, session=server, tries=5, wait=0), TOWN)
    assert len(server.asked) == 5


def test_fetch_gives_up_and_says_why():
    server = Server((503, b"busy"), (503, b"busy"))
    with pytest.raises(NoPicture, match="503"):
        fetch("SNPP", date(2026, 2, 17), SMALL, session=server, tries=2, wait=0)


def test_a_picture_is_downloaded_only_once_when_there_is_a_folder(tmp_path):
    server = Server((200, png(TOWN)))
    first = fetch("SNPP", date(2026, 2, 17), SMALL, session=server, folder=tmp_path)
    second = fetch("SNPP", date(2026, 2, 17), SMALL, session=server, folder=tmp_path)
    assert np.array_equal(first, second) and len(server.asked) == 1


def see_through(grey):
    """Like NASA's pictures: nothing at all where there is no data."""
    grey = np.asarray(grey, np.uint8)
    file = io.BytesIO()
    Image.fromarray(np.dstack([grey, grey, grey, np.where(grey > 0, 255, 0).astype(np.uint8)])).save(file, "PNG")
    return file.getvalue()


@pytest.mark.parametrize("early", [np.zeros((3, 4)), np.vstack([TOWN[:2], np.zeros((1, 4))])], ids=["empty", "half"])
def test_a_picture_that_nasa_has_not_finished_yet_is_asked_for_again(tmp_path, early):
    last_night = date.today() - timedelta(1)
    server = Server((200, see_through(early)), (200, see_through(TOWN)), (200, see_through(TOWN)))
    with suppress(NoPicture):
        fetch("NOAA20", last_night, SMALL, session=server, folder=tmp_path)
    assert np.array_equal(fetch("NOAA20", last_night, SMALL, session=server, folder=tmp_path), TOWN)
    fetch("NOAA20", last_night, SMALL, session=server, folder=tmp_path)
    assert len(server.asked) == 2


def test_an_old_night_without_data_is_not_asked_for_again(tmp_path):
    server = Server((200, see_through(np.zeros((3, 4)))))
    for _ in range(2):
        with pytest.raises(NoPicture, match="empty"):
            fetch("SNPP", date(2019, 5, 10), SMALL, session=server, folder=tmp_path)
    assert len(server.asked) == 1


def test_a_large_picture_is_read_without_a_second_copy_of_it():
    """All of India is 220 MB. Three copies at once were too much for a small machine."""
    grey = np.arange(1100 * 700, dtype=np.uint32).reshape(1100, 700) % 251
    content = png(grey)
    tracemalloc.start()
    picture = pictures._read(content)
    most = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert np.array_equal(picture[..., 0], grey) and (picture[..., 3] == 255).all()
    assert most < 1.5 * picture.nbytes


@pytest.mark.parametrize("mode", ["L", "RGB", "P"])
def test_other_kinds_of_png_are_read_as_colours_too(mode):
    file = io.BytesIO()
    Image.fromarray(np.tile(TOWN, (200, 1))).convert(mode).save(file, "PNG")
    picture = pictures._read(file.getvalue())
    assert picture.shape == (600, 4, 4) and np.array_equal(picture[..., 0], np.tile(TOWN, (200, 1)))


def test_an_unknown_satellite_or_a_night_outside_its_life_is_refused_without_asking():
    server = Server()
    with pytest.raises(NoPicture, match="SNPP"):
        fetch("SNPP", date(2026, 11, 3), SMALL, session=server)
    with pytest.raises(NoPicture, match="NOAA21"):
        fetch("NOAA21", date(2025, 11, 10), SMALL, session=server)
    with pytest.raises(ValueError):
        fetch("NOAA99", date(2026, 2, 17), SMALL, session=server)
    assert server.asked == []


def test_cells_that_repeat_an_older_picture_are_not_fresh():
    before = np.full((9, 9), 29, np.uint8)
    now = before.copy()
    now[:4, :4] = 33
    seen = fresh(now, [before])
    assert seen[:4, :4].all()
    assert not seen[6:, 6:].any()


def test_a_cell_that_went_back_to_an_older_value_is_not_fresh():
    oldest = np.full((9, 9), 96, np.uint8)
    middle = np.full((9, 9), 80, np.uint8)
    assert fresh(oldest, [middle]).all()
    assert not fresh(oldest, [oldest, middle]).any()


def test_a_steady_cell_among_changed_neighbours_is_fresh_and_no_data_never_is():
    before = np.full((9, 9), 29, np.uint8)
    now = np.full((9, 9), 33, np.uint8)
    now[4, 4] = 29
    now[8, 8] = 0
    seen = fresh(now, [before])
    assert seen[4, 4] and not seen[8, 8]


def test_any_layer_can_be_asked_for_with_its_colours_and_its_empty_cells():
    colours = np.zeros((2, 3, 4), np.uint8)
    colours[0] = [10, 20, 30, 255]
    file = io.BytesIO()
    Image.fromarray(colours).save(file, "PNG")
    server = Server((200, file.getvalue()))
    box = (7458406, -251922, 10964970, 7336642)
    got = ask("VIIRS_NOAA21_DayNightBand", date(2026, 12, 25), box, (3, 2), srs="EPSG:3857", session=server)
    assert np.array_equal(got, colours)
    asked = server.asked[0]
    assert (asked["SRS"], asked["TRANSPARENT"], asked["WIDTH"], asked["HEIGHT"]) == ("EPSG:3857", "TRUE", 3, 2)
    assert asked["BBOX"] == "7458406,-251922,10964970,7336642"
    assert "epsg3857" in server.addresses[0]


@pytest.mark.parametrize("setting, most", [(None, 3), ("1", 1)])
def test_only_a_few_pictures_are_asked_for_at_the_same_time(monkeypatch, setting, most):
    if setting:
        monkeypatch.setenv("LIT_DOWNLOADS", setting)

    class Slow:
        lock, now, most = threading.Lock(), 0, 0

        def get(self, url, params, timeout):
            with self.lock:
                self.now += 1
                self.most = max(self.most, self.now)
            time.sleep(0.02)
            with self.lock:
                self.now -= 1
            reply = requests.Response()
            reply.status_code, reply._content = 200, png(TOWN)
            return reply

    server = Slow()
    with ThreadPoolExecutor(12) as threads:
        list(threads.map(lambda _: fetch("SNPP", date(2026, 2, 17), SMALL, session=server), range(12)))
    assert server.most == most


def test_the_tests_do_not_wait_for_real_downloads(tmp_path):
    assert Path(tempfile.gettempdir()) == tmp_path
    with open(tmp_path / "lit-since-download-0", "w") as door:
        fcntl.flock(door, fcntl.LOCK_EX | fcntl.LOCK_NB)


@pytest.mark.network
def test_the_real_server_gives_hosapete():
    window = Window.around(15.2695, 76.3871, 20)
    grey = fetch("SNPP", date(2026, 2, 17), window)
    assert grey.shape == (41, 41)
    assert np.nanmax(light(grey)) > 5
