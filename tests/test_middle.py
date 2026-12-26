from datetime import date
from itertools import pairwise

import numpy as np
import pytest

from pipeline import middle as module
from pipeline.middle import EARLY, LATE, NIGHTS, choose, middle, path_gap, pick, pile, usable
from pipeline.nights import moonless
from pipeline.pictures import NoAnswer, NoPicture, Window, light


@pytest.mark.parametrize("years", [EARLY, LATE])
def test_moonless_nights_of_the_dry_season_are_spread_over_three_years(years):
    nights = choose(years)
    assert [night.year for night in nights] == [year for year in years for _ in range(NIGHTS // 3)]
    assert all(moonless(night) and night.month in (11, 12, 1, 2, 3, 4) for night in nights)
    assert all((after - before).days >= 5 for before, after in pairwise(nights))


def test_the_same_nights_are_chosen_every_time_and_only_while_the_satellite_worked():
    assert choose(EARLY) == choose(EARLY)
    assert min(choose(EARLY)) >= date(2012, 1, 19)
    assert max(choose(LATE)) <= date(2026, 4, 30)


@pytest.mark.parametrize("diwali", [date(2012, 11, 13), date(2013, 11, 3), date(2024, 10, 31), date(2025, 10, 20)])
def test_no_night_falls_on_diwali_or_chhath_when_towns_shine_brighter(diwali):
    assert not any(-3 <= (night - diwali).days <= 7 for night in choose(EARLY) + choose(LATE))


@pytest.mark.parametrize("years", [EARLY, LATE])
def test_a_period_looks_at_a_town_from_every_side_about_equally_often(years):
    nights = choose(years)
    near = [sum(path_gap(night, date(2020, 1, 1 + day)) <= 1 for night in nights) for day in range(16)]
    evenly = NIGHTS * 3 / 16
    assert evenly - 2 < min(near) and max(near) < evenly + 2


def test_the_satellite_flies_the_same_path_after_sixteen_nights_and_nearly_after_five():
    night = date(2020, 1, 1)
    assert path_gap(night, date(2020, 1, 17)) == 0
    assert path_gap(night, date(2020, 1, 6)) == path_gap(date(2020, 1, 6), night) == 1
    assert path_gap(night, date(2020, 1, 4)) == 7


def test_a_night_without_a_usable_picture_is_replaced_by_a_neighbour():
    usual = choose(EARLY)
    bad = usual[7]
    nights = choose(EARLY, accept=lambda night: night != bad)
    assert bad not in nights and len(nights) == len(usual)
    assert nights[:7] == usual[:7]
    assert abs((nights[7] - bad).days) <= 20


def test_a_period_without_enough_usable_pictures_is_refused():
    with pytest.raises(RuntimeError, match="2012"):
        choose(EARLY, accept=lambda night: night.year > 2012)


@pytest.mark.parametrize("missing, good", [(0, True), (1, True), (30, False)])
def test_a_picture_with_much_missing_data_is_not_usable(monkeypatch, missing, good):
    picture = np.full((100, 100), 33, np.uint8)
    picture[:missing] = 0
    monkeypatch.setattr(module, "get", lambda night, window: picture)
    assert usable(date(2016, 12, 10)) == good


def test_an_empty_picture_is_not_usable(monkeypatch):
    def nothing(night, window):
        raise NoPicture("empty")

    monkeypatch.setattr(module, "get", nothing)
    assert not usable(date(2019, 5, 10))


def test_a_failed_download_does_not_choose_another_night(monkeypatch):
    """The nights must be the same in every run."""

    def broken(night, window):
        raise NoAnswer("the server answered 503")

    monkeypatch.setattr(module, "get", broken)
    with pytest.raises(NoAnswer):
        usable(date(2019, 5, 10))


def stack(*greys, shape=(9, 9)):
    return np.stack([np.full(shape, grey, np.uint8) for grey in greys])


def test_the_middle_is_taken_in_light_and_not_in_grey():
    between = middle(stack(61, 212))[4, 4]
    assert between == pytest.approx((light(61) + light(212)) / 2, rel=0.01)
    assert between > 1.5 * float(light((61 + 212) // 2))


def test_the_brightest_and_the_darkest_sixth_of_the_nights_do_not_count():
    pictures = stack(*([96, 98] * 6))
    for night, grey in ((0, 255), (5, 250), (7, 7), (8, 13)):  # two boats, two clouds
        pictures[night] = grey
    assert (abs(middle(pictures) - light(96)) < 0.11).all()


def test_a_village_with_light_on_every_second_night_is_half_lit():
    assert middle(stack(*([24, 96] * 9)))[4, 4] == pytest.approx((light(24) + light(96)) / 2, abs=0.01)


def test_no_data_is_left_out_and_a_cell_that_was_never_seen_has_no_light():
    pictures = stack(0, 96, 0)
    pictures[:, 2, 2] = 0
    result = middle(pictures)
    assert result[4, 4] == pytest.approx(light(96), abs=0.01) and np.isnan(result[2, 2])


def test_an_old_value_that_nasa_repeats_under_clouds_counts_only_once():
    assert middle(stack(19, 96, 96, 96, 24)) == pytest.approx(light(24), abs=0.01)


def test_two_halves_of_a_period_share_no_look():
    pictures = stack(96, 96, 33, 41)  # the second night only repeats the first one
    assert middle(pictures, slice(0, None, 2)) == pytest.approx((light(96) + light(33)) / 2, abs=0.01)
    assert middle(pictures, slice(1, None, 2)) == pytest.approx(light(41), abs=0.01)


def test_the_result_does_not_depend_on_the_height_of_the_strips(monkeypatch):
    random = np.random.default_rng(1)
    pictures = random.choice(np.array([0, 7, 33, 61, 96], np.uint8), (8, 40, 30))
    pictures[2:, 14:28] = pictures[1, 14:28]  # two strips of repeated values, seen only at their edges
    whole = middle(pictures)
    monkeypatch.setattr(module, "STRIP", 7)
    assert np.array_equal(middle(pictures), whole, equal_nan=True)


def test_the_pictures_of_a_period_are_piled_up_in_the_order_of_their_nights(monkeypatch):
    window = Window(56320, 11776, 5, 4)
    monkeypatch.setattr(module, "get", lambda night, window: np.full((4, 5), night.day, np.uint8))
    chosen = [date(2024, 1, day) for day in range(1, 13)]
    pictures = pile(chosen, window)
    assert pictures.shape == (12, 4, 5)
    assert [int(picture.max()) for picture in pictures] == [int(picture.min()) for picture in pictures] == list(range(1, 13))


def test_every_picture_is_looked_at_before_the_nights_are_settled(monkeypatch):
    usual, tuesday = choose(LATE), date(2024, 1, 9)
    bad = (usual[4], usual[20], tuesday)
    monkeypatch.setattr(module, "usable", lambda night, window: night not in bad)
    spread, every = pick(LATE)
    assert len(spread) == NIGHTS and not {*bad} & {*spread, *every}


def test_the_moonless_tuesdays_are_used_too_because_the_history_needs_their_pictures(monkeypatch):
    monkeypatch.setattr(module, "usable", lambda night, window: True)
    spread, every = pick(EARLY)
    assert spread == choose(EARLY)
    assert every == sorted({*every}) and {*spread} < {*every}
    more = {*every} - {*spread}
    assert {night.strftime("%A") for night in more} == {"Tuesday"}
    assert date(2013, 1, 8) in more and date(2013, 1, 29) not in every  # new moon, full moon
    assert all(moonless(night) and night.month in (11, 12, 1, 2, 3, 4) for night in more)
