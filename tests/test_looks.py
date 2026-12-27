"""The places in these tests are invented, and so is the weather over them."""

from datetime import date, timedelta

import numpy as np
import pytest

from pipeline import looks
from pipeline.looks import choose
from pipeline.sentinel import Scene, Square

HERE = Square(20.0, 80.0)
TODAY = date(2026, 12, 27)
BARE, CLOUD, NOTHING = 5, 9, 0  # kinds of ground


def fields(size=100):
    """Bare and green fields of ten cells, with a dark pond."""
    kinds = np.random.default_rng(1).integers(0, 3, (size // 10, size // 10))
    colours = np.array([[0.16, 0.12, 0.08], [0.22, 0.17, 0.12], [0.05, 0.08, 0.04]])
    ground = colours[kinds].repeat(10, axis=0).repeat(10, axis=1)
    ground[:20, :20] = (0.02, 0.03, 0.02)
    return ground


def desert(size=100):
    """Bright sand without anything dark."""
    return np.full((size, size, 3), (0.34, 0.26, 0.17)) + np.random.default_rng(2).normal(0, 0.01, (size, size, 1))


class Sky:
    """The days on which a satellite passed: how much haze, cloud and darkness was in each picture."""

    def __init__(self, days, ground):
        self.days = {date.fromisoformat(day): weather for day, weather in days.items()}
        self.ground, self.built, self.looked = ground, ground, []

    def search(self, square, first, last):
        assert first <= last, "the server refuses this"
        return [
            Scene(str(day), day, 0, 100 * weather.get("cloud", 0), 44)
            for day, weather in sorted(self.days.items())
            if first <= day <= last
        ]

    def crop(self, scene, square, size):
        self.looked.append(str(scene.day))
        weather, kinds = self.days[scene.day], np.full(self.ground.shape[:2], BARE, np.uint8)
        ground = self.ground if scene.day.year < 2020 else self.built
        ground = np.clip(ground + weather.get("haze", 0) - np.array([0, 0, weather.get("brown", 0)]), 0, 1)
        dark = ground.min(axis=(0, 1))
        ground = dark + (ground - dark) * (1 - weather.get("mist", 0))
        hidden, missed = (round(weather.get(cloud, 0) * len(ground)) for cloud in ("cloud", "missed cloud"))
        ground[:hidden], kinds[:hidden] = 0.7, CLOUD
        ground[len(ground) - missed :] = 0.7
        if weather.get("black"):
            ground[:], kinds[:] = 0, NOTHING
        return ground.astype(np.float32), kinds


@pytest.fixture
def sky(monkeypatch):
    def over(days, ground=None):
        made = Sky(days, fields() if ground is None else ground)
        monkeypatch.setattr(looks, "search", made.search)
        monkeypatch.setattr(looks, "crop", made.crop)
        return made

    return over


@pytest.fixture
def then(sky):
    """The day that was chosen for the time before the light. Today there is a clear picture."""

    def ask(days, until=None, ground=None):
        sky({"2026-11-20": CLEAR} | days, ground)
        look, _ = choose(HERE, until=until, today=TODAY)
        return look and str(look.scene.day)

    return ask


@pytest.fixture
def now(sky):
    """The day that was chosen for today, when the picture from before the light is of this day."""

    def ask(like, days):
        sky({like: CLEAR} | days if like else days)
        _, look = choose(HERE, today=TODAY)
        return look and str(look.scene.day)

    return ask


CLEAR, HAZE, THIN_HAZE = {}, {"haze": 0.06}, {"haze": 0.012}


def hidden(monkeypatch, kinds):
    """The share of a place that counts as hidden. `kinds` has a number for each cell of 20 metres."""

    def crop(scene, square, size):
        step = len(kinds) // size
        mixed = kinds.reshape(size, step, size, step).mean(axis=(1, 3))
        return np.full((size, size, 3), 0.1, np.float32), mixed.round().astype(np.uint8)

    monkeypatch.setattr(looks, "crop", crop)
    return looks.look(Scene("a scene", TODAY, 0, 0.0, 44), HERE).hidden


def test_clouds_their_shadows_and_missing_data_hide_the_ground(monkeypatch):
    ground = np.full((250, 250), BARE)
    ground[:25] = -1
    shares = {kind: hidden(monkeypatch, np.where(ground < 0, kind, ground)) for kind in range(12)}
    assert shares == {kind: 0.1 if kind in (0, 1, 3, 8, 9, 10) else 0 for kind in range(12)}


def test_the_numbers_of_the_kinds_are_not_mixed(monkeypatch):
    """The server makes a smaller picture out of their means: dark ground (2) beside plants (4) becomes a shadow (3)."""
    chessboard = 2 + 2 * (np.indices((250, 250)).sum(axis=0) % 2)
    assert hidden(monkeypatch, chessboard) == 0


def test_the_light_is_judged_in_cells_of_40_metres(monkeypatch):
    """The limits were found in such cells. In smaller ones every place has darker and brighter corners."""
    chessboard = np.indices((250, 250)).sum(axis=0) % 2 * 0.2
    monkeypatch.setattr(looks, "crop", lambda *_: (chessboard[..., None].repeat(3, axis=2), np.full((250, 250), BARE)))
    seen = looks.look(Scene("a scene", TODAY, 0, 0.0, 44), HERE)
    assert (seen.haze, seen.contrast) == pytest.approx((0.1, 0))


def test_the_time_before_is_the_oldest_clear_picture(then):
    assert then({"2015-12-28": CLEAR, "2016-01-10": CLEAR, "2016-12-12": CLEAR}) == "2015-12-28"


@pytest.mark.parametrize("weather", [HAZE, {"cloud": 0.03}, {"black": True}, {"brown": 0.03}])
def test_a_clear_picture_some_weeks_later_is_better_than_a_spoilt_one(then, weather):
    assert then({"2015-11-28": weather, "2016-02-10": CLEAR}) == "2016-02-10"


def test_a_year_is_worth_waiting_for_against_haze_but_not_against_a_breath_of_it(then):
    assert then({"2016-01-10": HAZE, "2016-12-12": CLEAR}) == "2016-12-12"
    assert then({"2016-01-10": THIN_HAZE, "2016-12-12": CLEAR}) == "2016-01-10"


def test_haze_is_noticed_when_all_old_pictures_have_it(then):
    """Compared with each other they would look clear."""
    assert then({"2016-01-10": HAZE, "2016-02-10": HAZE, "2017-12-12": CLEAR}) == "2017-12-12"


def test_mist_is_noticed_although_the_dark_places_stay_dark(then):
    """It takes the contrast away. A little less of it is only another season."""
    clear = {"2016-01-10": CLEAR, "2016-02-10": CLEAR}
    assert then(clear | {"2015-12-28": {"mist": 0.4}}) == "2016-01-10"
    assert then(clear | {"2015-12-28": {"mist": 0.08}}) == "2015-12-28"


def test_a_cloud_is_noticed_that_the_makers_of_the_data_missed(then):
    days = {"2015-12-28": {"missed cloud": 0.3}, "2016-01-10": CLEAR, "2016-02-10": CLEAR}
    assert then(days) == "2016-01-10"


def test_clouds_in_other_pictures_do_not_make_a_clear_one_look_flat(then):
    """The brightest cells of those pictures are the clouds."""
    clouds = {"2016-01-10": {"cloud": 0.04}, "2016-02-10": {"cloud": 0.08}, "2016-12-12": {"cloud": 0.05}}
    assert then(clouds | {"2015-12-28": CLEAR}) == "2015-12-28"


def test_later_years_are_not_looked_at_when_they_cannot_win(sky):
    pictures = sky({"2016-01-10": CLEAR, "2016-12-12": CLEAR, "2017-12-12": CLEAR, "2026-11-20": CLEAR})
    choose(HERE, today=TODAY)
    assert sorted(pictures.looked) == ["2016-01-10", "2026-11-20"]


def test_a_scene_that_shows_nothing_does_not_take_the_place_of_a_clear_one(then):
    """In the first winter many scenes have no data for a place, although the list says that they hold it."""
    fortnight = {"2016-01-04": {"black": True}, "2016-01-07": {"black": True}, "2016-01-10": {"cloud": 0.004}}
    assert then(fortnight | {"2016-12-12": CLEAR}) == "2016-01-10"


def test_pictures_of_the_rainy_season_do_not_count(then):
    assert then({"2016-04-02": CLEAR, "2016-10-20": CLEAR, "2016-12-12": CLEAR}) == "2016-12-12"


def test_the_time_before_ends_when_the_light_came(then):
    days = {"2016-01-10": THIN_HAZE | {"cloud": 0.01}, "2016-12-12": CLEAR, "2017-02-10": CLEAR}
    assert then(days) == "2016-12-12"
    assert then(days, until=date(2016, 12, 12)) == "2016-01-10"
    assert then(days, until=date(2016, 1, 10)) is None


def test_no_season_is_asked_for_that_began_after_the_light(then):
    assert then({}, until=date(2016, 10, 1)) is None


def test_no_picture_is_better_than_a_cloud(sky):
    sky({"2016-01-10": {"cloud": 0.4}, "2016-12-12": {"black": True}, "2026-11-20": {"cloud": 0.2}})
    assert choose(HERE, today=TODAY) == (None, None)
    sky({})
    assert choose(HERE, today=TODAY) == (None, None)


def test_no_picture_is_better_than_one_in_thick_haze(then):
    assert then({"2016-01-10": {"haze": 0.15}}) is None


def test_bright_land_is_not_taken_for_haze(then):
    assert then({"2016-01-10": CLEAR, "2016-12-12": CLEAR}, ground=desert()) == "2016-01-10"
    assert then({"2016-01-10": HAZE, "2016-02-12": CLEAR}, ground=desert()) == "2016-02-12"


def test_dark_things_that_were_built_do_not_make_the_old_pictures_hazy(sky):
    """A solar park in the desert: today the darkest cells are ten times as dark as those of the sand."""
    pictures = sky({"2016-01-10": CLEAR, "2016-12-12": CLEAR, "2026-11-20": CLEAR}, desert())
    pictures.built = np.full((100, 100, 3), 0.03)
    then, now = choose(HERE, today=TODAY)
    assert (str(then.scene.day), str(now.scene.day)) == ("2016-01-10", "2026-11-20")
    assert "2016-12-12" not in pictures.looked


def test_now_is_the_newest_clear_picture_from_the_same_weeks_of_the_year(now):
    days = ("2025-12-20", "2026-01-14", "2026-03-20", "2026-11-20", "2026-12-20")
    clear = dict.fromkeys(days, CLEAR)
    assert now("2016-01-10", clear) == "2026-01-14"
    assert now("2016-03-28", clear) == "2026-03-20"
    assert now("2015-12-20", clear) == "2026-12-20"  # and not the one of last year
    assert now(None, clear) == "2026-12-20"


def test_now_is_from_other_weeks_when_the_same_ones_are_hidden(now):
    assert now("2016-01-10", {"2026-01-14": HAZE, "2026-02-01": CLEAR, "2026-11-20": CLEAR}) == "2026-02-01"
    clouds = {"2026-01-14": {"cloud": 0.5}, "2026-02-01": {"cloud": 0.2}, "2026-11-10": CLEAR}
    assert now("2016-01-25", clouds) == "2026-11-10"


def test_the_end_of_december_and_the_beginning_of_january_are_the_same_weeks(now):
    assert now("2016-01-03", {"2025-12-30": CLEAR, "2026-02-20": CLEAR}) == "2025-12-30"


def test_now_is_not_older_than_the_last_winter(now):
    assert now("2016-01-10", {"2025-01-10": CLEAR, "2026-02-20": CLEAR}) == "2026-02-20"


def test_not_every_scene_is_looked_at_where_the_satellite_passes_every_other_day(sky):
    days = {str(date(2026, 1, 1) + timedelta(n)): {"cloud": 0.002 * (n % 14)} for n in range(56)}
    pictures = sky(days)
    choose(HERE, today=TODAY)
    assert {"2026-01-15", "2026-01-29", "2026-02-12"} < set(pictures.looked)  # the least cloudy ones
    assert len(pictures.looked) <= 2 * (56 // 14 + 1)
