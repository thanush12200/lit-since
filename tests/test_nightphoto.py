import tracemalloc
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from pipeline.nightphoto import (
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


# --- towns


def test_moonlight_on_the_ground_is_taken_away_and_the_towns_stay():
    known = village_land()
    lamps, rest = towns(moonlit_ground(8) + 0.8 * known, known)
    town = known >= 4
    assert np.median(lamps[town] / known[town]) > 0.6
    assert lamps[known == 0].max() == 0
    assert abs(np.median(rest[town]) - 8) < 1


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


def test_nasas_heat_colours_become_kelvin():
    assert kelvin(np.array([0, 61, 145, 197, 240])) == pytest.approx([180.3, 210.4, 240.5, 270.6, 297.6], abs=1.1)


def test_a_storm_is_cloud_and_cold_mountains_are_not():
    heat = np.full(SHAPE, 290, np.float32)
    heat[:, 60:] = 250  # highland on a winter night, clear
    clear = np.ones(SHAPE, bool)
    storm = (slice(20, 50), slice(10, 40))
    heat[storm] = 200
    clear[storm] = False
    scene = clouds_by_heat(heat, ground_heat(heat, clear))
    assert scene[25:45, 15:35].mean() > 0.8
    assert scene[:, 80:].max() < 0.05


def test_a_small_gap_in_cold_cloud_is_not_taken_for_cold_ground():
    heat = np.full((240, 240), 285, np.float32)
    clear = np.ones(heat.shape, bool)
    heat[60:180, 60:180], clear[60:180, 60:180] = 225, False
    clear[115:125, 115:125] = True  # the mask is wrong here, the cloud is as cold as beside it
    ground = ground_heat(heat, clear)
    assert np.abs(ground - 285).max() < 3
    assert clouds_by_heat(heat, ground)[80:160, 80:160].min() > 0.5


def test_a_large_piece_of_cold_cloud_that_the_mask_calls_clear_does_not_become_a_black_hole():
    heat = np.full((400, 400), 280, np.float32)
    clear = np.ones(heat.shape, bool)
    heat[100:300, 100:300], clear[100:300, 100:300] = 235, False
    clear[170:230, 150:250] = True
    scene = clouds_by_heat(heat, ground_heat(heat, clear))
    assert scene[200, 200] > 0.1


def test_the_middle_of_a_very_large_storm_is_not_taken_for_ground():
    heat = np.full((600, 600), 290, np.float32)
    clear = np.ones(heat.shape, bool)
    storm = (slice(80, 520), slice(80, 520))
    heat[storm], clear[storm] = 205, False
    scene = clouds_by_heat(heat, ground_heat(heat, clear))
    assert scene[290:310, 290:310].min() > 0.8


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
