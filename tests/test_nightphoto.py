import tracemalloc
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from pipeline.nightphoto import (
    away_from,
    blur,
    clouds_by_heat,
    clouds_by_moon,
    develop,
    ground_heat,
    kelvin,
    light_scale,
    seen_light,
    stamp,
    towns,
    two_lines,
    unknown_lights,
    without_shine,
)

SHAPE = (96, 120)
RNG = np.random.default_rng(5)


def village_land(shape=SHAPE):
    """Known light: dark land on the left, towns of different size on the right."""
    known = np.zeros(shape, np.float32)
    known[10::12, 66::12] = 4
    known[16::24, 72::24] = 25
    known[40:44, 90:94] = 38
    return known


def moonlit_ground(level=8.0, shape=SHAPE):
    """Moonlight on open ground, with a little texture as the camera sees it."""
    return (level + RNG.normal(0, 0.05 * level, shape)).astype(np.float32)


def cloud(shape=SHAPE):
    """Bright moonlit cloud with wide structure that has nothing to do with towns."""
    rows, columns = np.indices(shape)
    return (22 + 8 * np.sin(rows / 7.0) * np.cos(columns / 9.0) + RNG.normal(0, 0.5, shape)).astype(np.float32)


# --- the scale of a night


def test_the_scale_of_a_night_is_found_from_ground_that_is_known_in_real_light():
    grey = RNG.integers(0, 256, (400, 400))
    truth = (grey / 255.0) ** 2 * 30
    measured = truth * RNG.normal(1, 0.1, grey.shape)
    scale = light_scale(grey, measured)
    assert np.allclose(scale[[60, 120, 200, 250]], (np.array([60, 120, 200, 250]) / 255) ** 2 * 30, rtol=0.05)


def test_the_scale_never_falls_and_has_a_value_for_a_grey_that_the_sample_does_not_hold():
    grey = RNG.integers(0, 256, (300, 300))
    grey[(grey > 90) & (grey < 100)] = 90
    measured = grey * 0.1 + RNG.normal(0, 2, grey.shape)
    scale = light_scale(grey, measured)
    assert np.all(np.diff(scale) >= 0)
    assert scale[90] <= scale[95] <= scale[100]


def test_a_sample_with_too_few_greys_gives_no_scale():
    grey = np.full((100, 100), 7)
    with pytest.raises(ValueError, match="greys"):
        light_scale(grey, grey * 1.0)


def test_where_nasas_picture_is_only_white_the_known_light_says_how_bright_a_city_is():
    scale = np.linspace(0, 12, 256).astype(np.float32)
    grey = np.array([[255, 255, 100, 100], [255, 255, 100, 100]], np.uint8)
    known = np.full((2, 4), 30, np.float32)
    seen = seen_light(grey, known, scale)
    assert seen[0, 0] == pytest.approx(30)
    assert seen[0, 1] == pytest.approx(scale[100])


def test_only_a_white_grey_takes_the_known_light():
    scale = np.linspace(0, 12, 256).astype(np.float32)
    every_grey = np.arange(256, dtype=np.uint8).repeat(2)[None].repeat(2, axis=0)
    seen = seen_light(every_grey, np.full(every_grey.shape, 30, np.float32), scale)[0]
    assert seen[:254] == pytest.approx(scale[:254])  # NASA's picture still tells how bright these are
    assert np.all(seen[254:] == 30)


# --- towns


def test_moonlight_on_the_ground_is_taken_away_and_the_towns_stay():
    known = village_land()
    lamps, rest = towns(moonlit_ground(8) + 0.8 * known, known)
    town = known >= 4
    assert np.median(lamps[town] / known[town]) > 0.6
    assert lamps[known == 0].max() == 0
    assert abs(np.median(rest[town]) - 8) < 1


def test_villages_are_drawn_with_their_light_however_small_they_are():
    known = village_land()
    small = np.array([0.7, 1, 1.5, 2], np.float32)
    known[10::12, 66::12] = np.resize(small, known[10::12, 66::12].shape)
    lamps, _ = towns(moonlit_ground(0.3) + 0.8 * known, known)
    for village in small:
        assert np.median(lamps[known == village]) > 0.6 * village


def test_a_cloud_hides_the_towns_below_it():
    known = village_land()
    lamps, rest = towns(cloud(), known)
    assert lamps.max() < 0.05 * known.max()
    assert np.corrcoef(rest.ravel(), cloud().ravel())[0, 1] > 0.95


def test_broken_cloud_with_patches_as_small_as_towns_is_not_taken_for_towns():
    shape = (192, 240)
    known = village_land(shape)
    patches = blur(np.random.default_rng(1).normal(0, 1, shape).astype(np.float32), 1.2)
    lamps, _ = towns(8 + 25 * np.clip(patches / patches.std(), 0, None), known)
    assert lamps.sum() < 0.03 * known.sum()  # 0.27 without a look at the pattern


@pytest.mark.parametrize("place", range(60, 64))
def test_around_a_city_without_light_the_villages_are_lost_in_a_circle_and_not_in_a_square(place):
    known = np.zeros((120, 120), np.float32)
    known[::3, ::3] = 4
    known[place, place] = 40
    seen = 1 + 0.8 * known
    seen[place, place] = 1
    lamps, _ = towns(seen, known)
    rows, columns = np.indices(known.shape)
    away, lost = np.hypot(rows - place, columns - place), lamps < 0.35 * known
    assert away[lost].max() < away[(known == 4) & ~lost].min() + 1


def test_dark_land_and_sea_get_no_lamps_however_bright_the_night_is():
    known = village_land()
    known[:, 60:] = 0  # nobody lives here
    known[:, :60] = 0.2  # the camera's own noise on dark land
    lamps, _ = towns(cloud(), known)
    assert lamps.max() == 0


def test_the_shine_of_the_sky_in_the_known_lights_is_not_taken_for_towns():
    known = village_land((192, 240)) + 0.7  # some nights NASA's corrected picture is not quite dark
    clean = without_shine(known)
    assert clean[known < 1].max() < 0.1
    assert clean[known > 4].min() > 3.8


def test_villages_around_a_large_city_are_not_lost_with_the_shine_of_the_sky():
    known = village_land((192, 240))
    known[60:100, 60:100] = 38
    known[known == 0] = 0.05
    assert np.allclose(without_shine(known), known, atol=0.1)


def test_the_moonlit_ground_does_not_turn_black_below_a_large_city():
    known = village_land((192, 240))
    rows, columns = np.indices(known.shape)
    known = np.maximum(known, 38 * np.exp(-((rows - 90) ** 2 + (columns - 120) ** 2) / 300)).astype(np.float32)
    seen = moonlit_ground(3, known.shape) + known**1.5 / 6  # the centre is brighter than a straight line says
    _, rest = towns(seen, known)
    assert rest[70:110, 100:140].min() > 2


def test_the_light_that_a_town_throws_on_its_surroundings_is_not_taken_for_cloud():
    known = village_land()
    _, rest = towns(moonlit_ground(3) + 0.8 * blur(known, 0.8), known)
    beside = (known == 0) & (np.roll(known, 1, 0) + np.roll(known, -1, 0) + np.roll(known, 1, 1) + np.roll(known, -1, 1) > 0)
    assert np.percentile(rest[beside], 95) < 4


def test_a_town_that_lost_its_light_is_not_drawn_from_the_map_of_known_lights():
    known = village_land()
    seen = moonlit_ground(0.3) + 0.8 * known
    dark = (slice(0, 48), slice(84, 120))
    seen[dark] = 0.3
    lamps, _ = towns(seen, known)
    assert lamps[dark][8:-12, 12:-8].max() < 0.5
    assert lamps[60:, 84:].max() > 10


def test_a_lamp_is_never_much_brighter_than_the_known_light():
    known = village_land()
    lamps, _ = towns(moonlit_ground(0.3) + 3 * known, known)
    assert np.all(lamps <= 1.2 * known + 1e-4)


# --- light that no map knows

NOTHING_KNOWN = np.zeros(SHAPE, np.float32)


def dark_sea(level):
    return (level + RNG.normal(0, 0.03, SHAPE)).astype(np.float32)


def test_boats_are_drawn_when_both_satellites_saw_them():
    first, second = dark_sea(0.2), dark_sea(0.3)
    first[30, 40] = second[31, 41] = 6
    boats = unknown_lights(first, second, NOTHING_KNOWN)
    assert boats.max() > 4
    assert np.count_nonzero(boats) <= 4


def test_lightning_that_only_one_satellite_saw_is_not_drawn_as_a_light():
    first, second = dark_sea(0.2), dark_sea(0.3)
    first[30, 20:60] = 30
    assert unknown_lights(first, second, NOTHING_KNOWN).max() == 0


def test_moonlit_mountains_are_not_drawn_as_lights():
    snow = 1.2 + 1.5 * (RNG.random(SHAPE) > 0.7)
    assert unknown_lights(dark_sea(0) + snow, dark_sea(0) + snow, NOTHING_KNOWN).max() == 0


def test_known_villages_do_not_grow_by_the_light_around_them():
    known = village_land()
    seen = dark_sea(0.2) + known + 0.2 * blur(known, 1.5)
    assert unknown_lights(seen, seen, known)[known > 0].max() == 0


# --- clouds


def test_moonlit_cloud_is_brighter_than_the_ground_and_the_sea():
    rest = moonlit_ground(6)
    rest[20:50, 20:60] += 20
    scene = clouds_by_moon(rest, np.zeros(SHAPE, np.float32), moon=6)
    assert scene[30:40, 30:50].mean() > 0.6
    assert scene[70:, 80:].mean() < 0.2


def test_a_clear_moonlit_night_stays_dark_instead_of_being_stretched_to_white():
    scene = clouds_by_moon(moonlit_ground(6), np.zeros(SHAPE, np.float32), moon=9)
    assert scene.mean() < 0.35


def painted(red):
    """NASA's picture of the heat: red and alpha."""
    return np.dstack([red, np.full(np.shape(red), 255)]).astype(np.uint8)


def test_nasas_heat_colours_become_kelvin():
    colours = painted([[0, 61, 145, 197, 240]])
    assert kelvin(colours)[0] == pytest.approx([180.3, 210.4, 240.5, 270.6, 297.6], abs=1.1)


def test_the_coldest_cells_of_a_storm_have_no_colour_and_are_as_cold_as_the_cells_beside_them():
    picture = painted(np.full((40, 40), 197))
    picture[10:20, 10:20, 0] = 5
    picture[14, 13:17, 1] = 0
    picture[30:, 30:, 1] = 0  # here nothing has arrived
    heat = kelvin(picture)
    assert np.all(heat[14, 13:17] == heat[12, 12])
    assert np.all(np.isnan(heat[31:, 31:]))
    assert np.all(heat[:9] > 270)


def night(land, cloud=(), kelvin=0):
    """The heat of a night with one cloud, and where the mask calls it clear."""
    heat, clear = np.array(land, np.float32), np.ones(np.shape(land), bool)
    if cloud:
        heat[cloud], clear[cloud] = kelvin, False
    return heat, clear


def ground(heat, clear, *before):
    return ground_heat(np.where(clear, heat, np.nan).astype(np.float32), before)


@pytest.mark.parametrize("nights_before", [6, 0])
def test_a_storm_is_cloud_and_cold_mountains_are_not(nights_before):
    land = np.full(SHAPE, 290, np.float32)
    land[:, 60:] = 250  # highland on a winter night
    heat, clear = night(land, (slice(20, 50), slice(10, 40)), 200)
    scene = clouds_by_heat(heat, ground(heat, clear, *nights_before * [night(land)]))
    assert scene[25:45, 15:35].mean() > 0.8
    assert scene[:, 80:].max() < 0.05


def test_the_cold_top_of_a_mountain_is_not_taken_for_cloud():
    land = np.full((200, 200), 290, np.float32)
    land[100:110, 100:110] = 274
    assert clouds_by_heat(land, ground(*night(land), *6 * [night(land)])).max() < 0.01


def valleys():
    """Mountains of 262 K with valleys that are 18 K warmer."""
    land = np.full((200, 200), 262, np.float32)
    land[:, 20:180:20] = land[:, 21:180:20] = land[:, 22:180:20] = 280
    return land


def test_nobody_sees_valleys_through_a_thick_cloud():
    scene = clouds_by_heat(np.full((200, 200), 225, np.float32), valleys())[60:140, 60:140]
    assert scene.mean() > 0.3
    assert np.ptp(scene) < 0.2 * scene.mean()


def test_fog_lies_in_the_valleys_and_the_mountains_are_free():
    land = valleys()
    scene = clouds_by_heat(np.minimum(land, 262), land)[60:140, 60:140]
    valley = land[60:140, 60:140] > 270
    assert scene[valley].min() > 0.05
    assert np.median(scene[~valley]) < 0.01


@pytest.mark.parametrize(("share", "rows"), [(0.1, 100), (0.4, 100), (1, 60)])
def test_a_cold_cloud_has_no_black_hole_where_the_mask_calls_it_clear(share, rows):
    land = np.full((400, 400), 280, np.float32)
    heat, clear = night(land, (slice(100, 300), slice(100, 300)), 257)
    clear[150 : 150 + rows, 150:250] |= np.random.default_rng(2).random((rows, 100)) < share
    scene = clouds_by_heat(heat, ground(heat, clear, night(land)))
    assert scene[150:250, 150:250].min() > 0.9 * scene[260:280, 150:250].mean() > 0.1


def test_the_middle_of_a_very_large_storm_is_not_taken_for_ground():
    land = np.full((600, 600), 290, np.float32)
    heat, clear = night(land, (slice(80, 520), slice(80, 520)), 205)
    scene = clouds_by_heat(heat, ground(heat, clear, night(land)))
    assert scene[290:310, 290:310].min() > 0.8


def test_the_first_cold_night_of_winter_is_not_taken_for_cloud():
    land = np.full((400, 400), 285, np.float32)
    land[:200] = 270
    heat, clear = night(land - 20, (slice(150, 250), slice(150, 250)), 215)
    scene = clouds_by_heat(heat, ground(heat, clear, night(land)))
    assert scene[clear].max() < 0.05
    assert scene[160:240, 160:240].min() > 0.2


@pytest.mark.parametrize("nights_without_a_mask", [0, 1])
def test_when_nobody_knows_what_is_clear_tonight_the_weather_is_that_of_the_newest_night(nights_without_a_mask):
    land = np.full((400, 400), 285, np.float32)
    frost, nowhere = land - 20, np.zeros(land.shape, bool)
    before = [*3 * [night(land)], night(frost), *nights_without_a_mask * [(frost, nowhere)]]
    assert clouds_by_heat(frost, ground(frost, nowhere, *before)).max() < 0.01


MONSOON = slice(80, 320), slice(80, 320)  # clouds stay here for weeks


def test_ground_that_no_night_has_shown_is_as_warm_as_the_ground_around_it():
    land = np.full((400, 400), 290, np.float32)
    heat, clear = night(land, MONSOON, 230)
    assert ground(heat, clear, *6 * [night(land, MONSOON, 240)]) == pytest.approx(land, abs=1)


def test_a_clear_night_without_heat_says_nothing_about_the_ground():
    land = np.full((400, 400), 290, np.float32)
    heat, clear = night(land, MONSOON, 240)
    without = np.full(land.shape, np.nan, np.float32), np.ones(land.shape, bool)
    assert ground(heat, clear, (heat, clear), without) == pytest.approx(land, abs=1)


def test_a_cloud_that_one_night_has_called_clear_does_not_become_a_black_hole():
    land = np.full((400, 400), 290, np.float32)
    heat, clear = night(land, MONSOON, 240)
    wrong = night(land, MONSOON, 240)
    wrong[1][150:250, 150:250] = True
    assert ground(heat, clear, *5 * [(heat, clear)], wrong) == pytest.approx(land, abs=3)


def test_the_ground_is_at_least_as_warm_as_the_warmest_cloud_above_it():
    land = np.full((400, 400), 270, np.float32)
    heat, clear = night(land, MONSOON, 260)  # a warm sea, never clear, beside cold land
    thin = night(land, MONSOON, 285)
    assert ground(heat, clear, (heat, clear), thin, (heat, clear))[MONSOON].min() > 284


def test_a_speck_of_cloud_that_was_always_called_clear_does_not_become_a_black_speck():
    land = np.full((200, 200), 290, np.float32)
    heat, clear = night(land, (slice(40, 160), slice(40, 160)), 230)
    before = land.copy()
    before[::20, ::20] = 225
    scene = clouds_by_heat(heat, ground(heat, clear, night(before)))
    assert scene[60:140, 60:140].min() > 0.5 * np.median(scene[60:140, 60:140])


def test_without_a_clear_cell_nobody_knows_how_warm_the_ground_is():
    everywhere = night(np.full(SHAPE, 230), (slice(None), slice(None)), 230)
    assert ground(*everywhere, everywhere) is None


# --- the photograph


def test_the_colours_are_those_of_the_project():
    lamps = np.zeros(SHAPE, np.float32)
    lamps[30:34, 30:34] = 2
    lamps[60:70, 60:70] = 38
    picture = develop(np.zeros(SHAPE, np.float32), lamps)
    assert picture.dtype == np.uint8
    assert picture[5, 100] == pytest.approx((10, 13, 24), abs=1)
    village, city = picture[32, 32].astype(int), picture[65, 65].astype(int)
    assert village[0] > village[1] + 40 > village[2] + 60
    assert city.min() > 150
    assert city[0] >= city[1] >= city[2]


def test_the_area_of_the_clock_is_darker_and_the_rest_is_untouched():
    shape = (200, 60)
    scene = np.full(shape, 0.4, np.float32)
    plain = develop(scene, np.zeros(shape, np.float32)).astype(int)
    dimmed = develop(scene, np.zeros(shape, np.float32), clock=(50, 90)).astype(int)
    assert dimmed[10, 30, 0] == pytest.approx(0.55 * plain[10, 30, 0], abs=1)
    assert np.array_equal(dimmed[95:], plain[95:])
    assert np.all(np.diff(dimmed[:, 30, 0]) >= 0)


@pytest.mark.parametrize("step", [towns, unknown_lights, develop])
def test_no_step_needs_the_memory_of_more_than_fifteen_pictures(step):
    """One picture for the computer has 16 MB, two satellites are in memory at once, and the limit is 1.5 GB."""
    picture = np.ones((800, 1280), np.float32)
    ingredients = (picture,) * (3 if step is unknown_lights else 2)
    tracemalloc.start()
    step(*ingredients)
    _, highest = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert highest / picture.nbytes < 15


def test_the_way_to_the_nearest_of_some_cells_is_counted_in_cells():
    gone = np.zeros((300, 500), bool)
    gone[:100, :200] = True
    away = away_from(gone)
    assert away[50, 100] == 0
    assert away[200, 100] == pytest.approx(100, abs=16)
    assert away[50, 400] == pytest.approx(200, abs=16)
    assert away[180, 260] == pytest.approx(100, abs=16)  # 80 rows and 60 columns
    assert away_from(np.zeros((300, 500), bool)).min() > 1000


def test_the_date_is_that_of_the_morning_after_the_night():
    assert two_lines(date(2026, 12, 25)) == ("26 December 2026", "about 1:30 in the morning")
    assert two_lines(date(2026, 12, 31))[0] == "1 January 2027"


def test_the_date_can_be_read_on_black_sea_and_on_bright_cloud():
    for level in (12, 170):
        before = np.full((200, 500, 3), level, np.uint8)
        after = stamp(before, ("26 December 2026", "about 1:30 in the morning"), (40, 80), 30)
        changed = np.argwhere(np.any(after != before, axis=2))
        assert changed[:, 1].min() >= 20  # nothing far outside the place that was asked for
        assert changed[:, 0].min() >= 60
        assert changed[:, 0].max() <= 170
        assert int(after[80:140].max()) - int(after[80:140].min()) > 100


def test_the_font_comes_with_its_licence():
    folder = Path(__file__).parents[1] / "pipeline" / "fonts"
    assert "SIL Open Font License" in (folder / "OFL.txt").read_text(encoding="utf-8-sig")
    assert list(folder.glob("AnekLatin*.ttf"))
