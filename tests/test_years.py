import json
from datetime import date

import numpy as np
import pytest
from PIL import Image

from pipeline.history import weeks
from pipeline.pictures import to_grey
from pipeline.spots import FIRST_FAR
from pipeline.years import BEFORE_2012, build, came, filled, join, main, ranks, since, yearly

NO = np.nan  # a year with fewer than nine clear weeks


def year_and_pace(*light):
    return since(light, first=2012)


# Known places, light of each year from 2012 on
FACTORY = [0.5, 0.5, 0.5, 0.7, 0.5, 0.3, 1.7, 4.0, 7.3, 6.9, 7.3, 7.4, 7.3, 7.6, 7.7]
MINE = [0.4, 0.3, 0.4, 0.4, 0.3, 0.4, 0.4, 0.3, 0.4, 0.4, 2.8, 3.5, 6.9, 9.3, 13.6]
TOWN = [0.5, 0.3, 0.5, 2.4, 3.4, 3.5, 1.3, 4.6, 4.4]
OLD_TOWN = [10.8, 11.2, 11.9, 12.1, 12.8, 13.0, 13.9, 14.1, 14.0, 14.6, 15.9, 17.0, 17.6, 18.0, 18.3]


def test_a_factory_came_on_while_it_was_built():
    assert year_and_pace(*FACTORY) == (2018, False)


def test_a_mine_that_keeps_growing_came_on_in_its_first_bright_year():
    assert year_and_pace(*MINE) == (2022, False)


def test_a_town_keeps_its_year_when_one_later_year_is_weak():
    assert year_and_pace(*TOWN) == (2015, False)


def test_an_old_town_was_lit_before_2012_however_much_it_grew():
    assert year_and_pace(*OLD_TOWN) == (BEFORE_2012, False)
    assert year_and_pace(*np.linspace(2.0, 9.0, 15)) == (BEFORE_2012, False)


def test_a_faint_steady_town_is_not_new_only_because_the_pictures_became_brighter():
    faint = [1.7, 1.2, 1.1, 1.1, 1.3, 1.0, 1.1, 1.1, 1.3, 1.4, 1.8, 2.2, 2.2]
    assert year_and_pace(*faint) == (BEFORE_2012, False)


def test_a_faint_place_that_suddenly_has_four_times_the_light_came_on_then():
    faint = [1.3, 0.8, 1.0, 0.9, 1.0, 0.9, 0.9, 0.9, 0.9, 3.7, 3.9, 3.4, 3.2]
    assert year_and_pace(*faint) == (2021, False)


def test_one_bright_year_is_not_a_start():
    assert year_and_pace(0.5, 0.4, 6.0, 0.5, 0.4, 0.5, 0.5) == (None, False)
    assert year_and_pace(0.5, 0.4, 6.0, 0.5, 0.4, 0.5, 5.0, 5.5, 5.2) == (2018, False)
    assert year_and_pace(0.5, 0.4, 6.0, 0.5, 5.0, 5.5, 5.2) == (2016, False)
    assert year_and_pace(3.0, 3.1, 20.0, 3.2, 3.1, 3.3) == (BEFORE_2012, False)


def test_one_dark_year_is_forgiven_and_two_are_not():
    assert year_and_pace(0.5, 0.4, 4.0, 4.2, 0.5, 4.1, 4.4) == (2014, False)
    assert year_and_pace(0.5, 0.4, 4.0, 4.2, 0.5, 0.5, 4.1, 4.4) == (2018, False)


def test_a_dark_year_in_a_town_is_not_followed_by_a_start():
    assert year_and_pace(3.0, 3.1, 3.2, 1.0, 3.2, 3.3, 3.1) == (BEFORE_2012, False)


def test_a_light_that_loses_half_of_its_first_brightness_has_stayed():
    assert year_and_pace(0.5, 0.4, 0.5, 2.6, 1.4, 1.3, 1.2, 1.3) == (2015, False)


def test_a_light_that_went_out_again_has_no_year():
    assert year_and_pace(0.5, 0.4, 4.0, 4.2, 4.1, 0.5, 0.4, 0.5) == (None, False)
    assert year_and_pace(8.0, 8.2, 7.9, 0.5, 0.4, 0.5, 0.4) == (None, False)


def test_open_land_has_no_year():
    assert year_and_pace(0.5, 0.3, 0.7, 0.4, 0.6, 0.5, 0.7, 0.8, 0.9) == (None, False)


def test_light_that_grew_step_by_step_out_of_the_dark_says_so():
    year, slowly = year_and_pace(0.5, 0.6, 0.7, 0.9, 1.1, 1.3, 1.6, 2.0, 2.4, 2.9, 3.5, 4.2)
    assert (year, slowly) == (2018, True)


def test_a_place_that_was_lit_in_2012_gets_no_later_year():
    assert year_and_pace(*[10.0] * 6, 2.0, 2.0, 2.0, *[10.0] * 6) == (BEFORE_2012, False)
    assert year_and_pace(3.0, 3.0, 3.0, 1.0, 1.0, 3.0, 3.1, 3.0) == (BEFORE_2012, False)
    assert year_and_pace(10.0, 10.0, 10.0, 10.0, 30.0, 30.0, 31.0) == (BEFORE_2012, False)
    assert year_and_pace(8.0, 8.0, 8.0, 0.5, 0.4, 0.5, 8.0, 8.1) == (None, False)  # it was out for three years


def test_a_light_that_was_there_for_some_years_did_not_come_on_later():
    assert year_and_pace(1.2, 3.0, 3.1, 3.0, 1.0, 1.0, 3.2, 3.1) == (BEFORE_2012, False)
    assert year_and_pace(0.5, 0.6, 0.7, 0.9, 1.1, 1.3, 1.6, 2.0, 2.4, 8.0, 8.1, 8.2) == (2018, True)


def test_a_year_with_too_few_clear_nights_does_not_hide_the_start():
    assert year_and_pace(0.5, NO, 0.4, 4.0, NO, 4.2, 4.4) == (2015, False)
    assert year_and_pace(0.5, 0.4, NO, 4.0, 4.2, 4.4) == (None, False)  # it may have been 2014
    assert year_and_pace(0.5, NO, NO, NO, NO, 8.0, 8.1, 8.2) == (None, False)
    assert year_and_pace(0.6, 0.7, 0.9, 1.2, NO, 1.6, 2.0, 2.4, 2.9, 3.5) == (None, False)


def test_the_last_year_must_be_bright_because_no_later_year_can_confirm_it():
    assert year_and_pace(*[0.5] * 14, 1.6) == (None, False)
    assert year_and_pace(*[0.5] * 14, 2.9) == (None, False)
    assert year_and_pace(*[0.5] * 14, 3.1) == (2026, False)
    assert year_and_pace(0.5, 0.6, 0.7, 0.9, 1.1, 1.3, 1.6) == (None, False)


def test_nothing_is_claimed_about_2012_when_2012_was_not_seen():
    assert year_and_pace(NO, 5.0, 5.1, 5.2, 5.0) == (None, False)
    assert year_and_pace(NO, 0.5, 0.4, 5.2, 5.0) == (2015, False)
    assert year_and_pace(NO, NO, NO, NO) == (None, False)


@pytest.mark.parametrize("seed", range(20))
def test_the_noise_of_ordinary_years_never_makes_a_start(seed):
    noise = np.random.default_rng(seed).normal(1, 0.1, 15)
    brighter = np.where(np.arange(15) >= 8, 1.16, 1.0)
    for level in (0.8, 1.2, 1.5, 3.0, 12.0):
        assert since(level * noise * brighter, first=2012)[0] in (BEFORE_2012, None)


# --- when most of the light came ---

# A place with the light of some villages, beside which something large was built
AIRPORT = [1.0, 1.1, 1.2, 1.1, 1.4, 1.9, 2.0, 1.8, 1.4, 1.3, 1.7, 19.0, 18.2, 17.0, 19.5]


def test_a_sudden_light_beside_villages_has_the_year_in_which_it_came():
    assert year_and_pace(*AIRPORT) == (BEFORE_2012, False)
    assert came(AIRPORT) == 2023


def test_a_place_that_was_dark_has_both_years():
    assert (year_and_pace(*FACTORY)[0], came(FACTORY)) == (2018, 2020)
    assert (year_and_pace(*MINE)[0], came(MINE)) == (2022, 2024)


def test_a_place_that_grew_evenly_has_no_such_year():
    assert came(np.linspace(2.0, 9.0, 15)) is None
    assert came([2.4, 2.8, 3.4, 4.8, 4.9, 4.8, 5.9, 7.9, 8.8, 9.1, 9.1, 11.4, 11.9, 13.9, 16.1]) is None


def test_a_place_without_twice_its_first_light_has_no_such_year():
    assert came(OLD_TOWN) is None
    assert came([3.0] * 7 + [5.8] * 8) is None
    assert came([0.2] * 7 + [0.7] * 8) is None  # open land in better pictures


def test_light_that_did_not_stay_did_not_come():
    assert came([1.0] * 8 + [9.0] + [1.0] * 6) is None
    assert came([1.0] * 14 + [9.0]) is None  # no later year can confirm it
    assert came([1.0] * 13 + [9.0, 9.0]) == 2025


def test_more_than_half_of_the_growth_lies_in_the_three_years():
    steps = [1.0] * 5 + [4.0] * 4 + [9.0] * 6  # three in 2017, five in 2021
    assert came(steps) == 2021
    assert came([1.0] * 5 + [5.0] * 4 + [9.0] * 6) is None  # two equal steps


def test_years_that_were_not_seen_move_the_three_years_or_leave_them_out():
    before, after = [1.0] * 8, [9.0] * 5  # until 2019, and from 2022 on
    assert came([*before, 1.0, NO, *after]) == 2022
    assert came([*before, NO, NO, *after]) == 2021  # all of it came after 2019 and until 2022
    assert came([*before[:-1], NO, NO, NO, *after]) is None
    assert came([NO] * 3 + [1.0] * 6 + [9.0] * 6) is None  # nobody saw the beginning
    assert came([1.0, 1.0, 1.0, None, 1.0, 1.0, 1.0, 1.0, 1.0, *[9.0] * 6]) == 2021  # as it is written in years.json


@pytest.mark.parametrize("seed", range(20))
def test_the_noise_of_ordinary_years_is_no_growth(seed):
    chance = np.random.default_rng(seed)
    assert came(4.0 * chance.lognormal(0, 0.15, 15)) is None


def table(folder, year, lights=((7, 48, 30), (9, 30, 40)), level=5.0, seen=None, swing=(0.2, 0.2)):
    """A year as pipeline.history writes it. The slices are darker at the edges, like a town."""
    nights, lights = weeks(year), np.array(lights, np.int32)
    slope = 10 ** (-np.abs(np.arange(48) - 24) / 24)
    spread = np.resize(swing, len(lights))[:, None]
    noise = np.random.default_rng(year).lognormal(0, spread, (len(nights), len(lights), 48))
    folder.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        folder / f"{year}.npz",
        nights=np.array(nights, "datetime64[D]"),
        lights=lights,
        slices=to_grey(level * slope * noise),
        light=np.full((len(nights), len(lights)), level, np.float32),
        seen=np.ones((len(nights), len(lights)), bool) if seen is None else seen,
        looks=np.zeros((4, 6), np.uint8),
    )


def test_the_light_of_a_year_is_the_middle_of_its_clear_weeks():
    nights = weeks(2013)
    bright, seen = np.full(len(nights), 3.0), np.ones(len(nights), bool)
    bright[10:40], seen[10:40] = 80.0, False
    bright[:3] = 50.0
    values, number = yearly(nights, bright[:, None], seen[:, None], [2013])
    assert (values[0, 0], number[0, 0]) == (3.0, 23)


def test_the_year_follows_from_the_printed_values(tmp_path):
    table(tmp_path / "history", 2012, level=0.5)
    for year in range(2013, 2017):
        table(tmp_path / "history", year, level=0.5)
    table(tmp_path / "history", 2017, level=1.4951)  # printed as 1.5
    table(tmp_path / "history", 2018, level=1.6)
    build(tmp_path, tmp_path / "site", today=date(2026, 12, 26))
    [first, _] = json.loads((tmp_path / "history" / "years.json").read_text())["lights"]
    assert first["light"][5] == 1.5
    assert first["since"] == 2017


def test_a_year_needs_nine_clear_weeks():
    nights = weeks(2013)
    seen = np.zeros((len(nights), 2), bool)
    seen[5:14, 0] = True
    seen[5:13, 1] = True
    values, number = yearly(nights, np.full((len(nights), 2), 4.0), seen, [2012, 2013])
    assert number.tolist() == [[0, 0], [9, 8]]
    assert values[1, 0] == 4.0
    assert np.isnan(values[1, 1]) and np.isnan(values[0]).all()


def test_a_row_without_data_takes_the_last_one_that_has_some():
    rows = np.zeros((6, 48), np.uint8)
    rows[1], rows[4] = 90, 50
    rows[4, :10] = 0
    got = filled(rows)
    assert (got[0] == 90).all() and (got[1:4] == 90).all()
    assert (got[4:, :10] == 90).all() and (got[4:, 10:] == 50).all()
    assert filled(np.zeros((3, 48), np.uint8)).shape == (3, 48)


def town(number, light=5.0, before=2.0, state="Karnataka", yearly=False):
    return {"id": number, "light": light, "before": before, "state": state, "yearly": yearly}


CELLS = {7: (48, 30), 9: (30, 40)}  # as in `table`


def town_list(folder, *towns):
    """towns.json and the lights of `table` that are not in it."""
    towns = towns or (town(7), town(9))
    for one in towns:
        one["x"], one["y"] = CELLS.get(one["id"], (one["id"], 5))
    (folder / "towns.json").write_text(json.dumps({"lights": towns}))
    return [(one["id"], one["x"], one["y"]) for one in sorted(towns, key=lambda one: one["id"])]


@pytest.fixture(autouse=True)
def two_towns(tmp_path):
    town_list(tmp_path)


def test_the_files_of_a_river(tmp_path):
    clouds = np.ones((53, 2), bool)
    clouds[20:30, 0] = False
    table(tmp_path / "history", 2013, level=0.5, seen=clouds)
    for year in (2014, 2015):
        table(tmp_path / "history", year, level=9.0)
    build(tmp_path, tmp_path / "site", today=date(2026, 12, 26))

    told = json.loads((tmp_path / "site" / "river" / "7.json").read_text())
    assert (told["made"], told["light"]) == ("2026-12-26", 7)
    assert (told["first"], told["step"], told["weeks"]) == ("2012-01-24", 7, 771)
    seen = np.array([letter == "1" for letter in told["seen"]])
    row = {night: i for i, night in enumerate(weeks())}
    assert len(seen) == 771
    assert not seen[: row[date(2013, 1, 1)]].any() and not seen[row[date(2015, 12, 29)] + 1 :].any()
    assert np.array_equal(seen[row[date(2013, 1, 1)] :][:53], clouds[:, 0])
    assert told["years"]["first"] == 2012
    assert told["years"]["light"][:5] == [None, 0.5, 9.0, 9.0, None]
    assert len(told["years"]["light"]) == len(told["years"]["nights"]) == 15
    assert told["years"]["nights"][0] == 0 and told["years"]["nights"][2] > 30
    assert (told["since"], told["slowly"]) == (2014, False)

    with Image.open(tmp_path / "site" / "river" / "7.webp") as picture:
        assert picture.size == (48, 771)
        river = 10 ** ((np.asarray(picture.convert("L")) - 0.5) / 159.3) - 1  # as the website reads it
    lit = river[row[date(2014, 1, 7)] : row[date(2015, 12, 29)], 24]
    assert np.median(lit) == pytest.approx(9.0, rel=0.15)
    assert river[600:, 24].min() > 4, "a week without data must not look dark"


def test_both_files_of_a_light_stay_under_8_kilobytes_even_when_it_is_restless(tmp_path):
    for year in range(2012, 2027):
        table(tmp_path / "history", year, level=6.0, swing=(0.2, 0.7))
    build(tmp_path, tmp_path / "site", today=date(2026, 12, 26))
    river = tmp_path / "site" / "river"
    assert sorted(file.name for file in river.iterdir()) == ["7.json", "7.webp", "9.json", "9.webp"]
    for number in (7, 9):
        assert sum(file.stat().st_size for file in river.glob(f"{number}.*")) < 8000


def test_the_river_of_a_light_that_nobody_has_named_is_not_for_the_website(tmp_path):
    town_list(tmp_path, town(7))
    (tmp_path / "lights.json").write_text(json.dumps({"lights": [{"id": FIRST_FAR, "x": 30, "y": 40}]}))
    table(tmp_path / "history", 2013, lights=((7, 48, 30), (FIRST_FAR, 30, 40)))
    build(tmp_path, tmp_path / "site", today=date(2026, 12, 26))
    assert {file.stem for file in (tmp_path / "site" / "river").iterdir()} == {"7"}
    assert {file.stem for file in (tmp_path / "river").iterdir()} == {str(FIRST_FAR)}


def test_near_a_border_the_river_has_one_value_a_year(tmp_path):
    town_list(tmp_path, town(7, yearly=True), town(9))
    clouds = np.ones((53, 2), bool)
    clouds[8:] = False  # eight clear weeks are too few
    table(tmp_path / "history", 2013, level=2.0)
    table(tmp_path / "history", 2014, level=6.0, seen=clouds[:52])
    table(tmp_path / "history", 2015, level=9.0, swing=(0.6, 0.6))
    build(tmp_path, tmp_path / "site", today=date(2026, 12, 26))
    row = {night: i for i, night in enumerate(weeks())}
    swings = {}
    for number in (7, 9):
        told = json.loads((tmp_path / "site" / "river" / f"{number}.json").read_text())
        assert told["yearly"] is (number == 7)
        in_2014 = told["seen"][row[date(2014, 1, 7)] : row[date(2014, 12, 30)] + 1]
        assert ("1" in in_2014) is (number == 9)
        with Image.open(tmp_path / "site" / "river" / f"{number}.webp") as picture:
            rows = np.asarray(picture.convert("L"))[row[date(2015, 3, 3)] : row[date(2015, 11, 3)]]
        swings[number] = np.ptp(rows, axis=0).mean()  # the packing blurs the first and the last weeks
    assert swings[7] < 3 < 40 < swings[9]


def test_a_town_is_ranked_among_the_towns_of_its_state():
    others = [town(number, light=5.0, before=5.0) for number in range(1, 21)]
    grown, dim = town(50, light=6.0, before=0.1), town(51, light=1.2, before=0.1)
    small = [town(60, state="Goa"), town(61, state="Goa")]
    told = ranks([*others, grown, dim, *small])
    assert told[50] == {"state": "Karnataka", "more_than": 20, "of": 20}
    assert told[1] == {"state": "Karnataka", "more_than": 0, "of": 20}
    assert not {51, 60, 61} & set(told)  # too dark to follow, and too few towns to compare with


def test_the_rank_is_in_the_file_of_the_river(tmp_path):
    towns = [town(7, light=9.0), town(9), *(town(number) for number in range(100, 130))]
    table(tmp_path / "history", 2013, lights=town_list(tmp_path, *towns))
    build(tmp_path, tmp_path / "site", today=date(2026, 12, 26))
    told = json.loads((tmp_path / "site" / "river" / "7.json").read_text())
    assert told["grown"] == {"state": "Karnataka", "more_than": 31, "of": 31}


def test_the_other_parts_get_all_years_in_one_file(tmp_path):
    table(tmp_path / "history", 2013, level=4.0)
    build(tmp_path, tmp_path / "site", today=date(2026, 12, 26))
    told = json.loads((tmp_path / "history" / "years.json").read_text())
    assert told["made"] == "2026-12-26" and told["first"] == 2012 and told["years"] == [2013]
    assert [one["id"] for one in told["lights"]] == [7, 9]
    assert told["lights"][0]["light"][1] == 4.0
    assert told["lights"][0]["since"] is None


def test_years_that_were_made_for_other_lights_are_refused(tmp_path):
    table(tmp_path, 2013)
    table(tmp_path, 2014, lights=((7, 48, 31), (9, 30, 40)))
    with pytest.raises(ValueError, match="2014"):
        join(sorted(tmp_path.glob("*.npz")))


def test_years_that_belong_to_an_older_list_of_towns_are_refused(tmp_path):
    table(tmp_path / "history", 2013)
    town_list(tmp_path, town(7), town(8))  # light 9 has another number now
    with pytest.raises(ValueError, match="another list of lights"):
        build(tmp_path, tmp_path / "site")
    assert not (tmp_path / "site").exists()


def test_the_program_takes_no_arguments(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LIT_WORK", str(tmp_path))
    monkeypatch.setenv("LIT_SITE", str(tmp_path / "site"))
    table(tmp_path / "history", 2013)
    with pytest.raises(SystemExit) as stopped:
        main(["--check"])
    assert stopped.value.code == 2 and not (tmp_path / "site").exists()
    main([])
    assert "2 rivers" in capsys.readouterr().out


def test_without_a_finished_year_it_says_what_to_run_first(tmp_path):
    with pytest.raises(FileNotFoundError, match=r"run pipeline\.history first"):
        build(tmp_path, tmp_path / "site")
    assert not (tmp_path / "site").exists()
