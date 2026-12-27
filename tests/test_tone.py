"""The places in these tests are invented."""

import numpy as np
import pytest

from pipeline.tone import develop


def land(*colours, size=60, seed=1):
    """Fields of six cells in these colours, each a little different."""
    chance = np.random.default_rng(seed)
    kinds = chance.integers(0, len(colours), (size // 6, size // 6))
    fields = np.array(colours)[kinds] * chance.uniform(0.85, 1.15, (size // 6, size // 6, 1))
    return fields.repeat(6, axis=0).repeat(6, axis=1).astype(np.float32)


SOIL, CROPS, WOODS, SAND = (0.17, 0.12, 0.08), (0.05, 0.08, 0.035), (0.025, 0.04, 0.02), (0.36, 0.28, 0.19)
FIELDS = land(SOIL, SOIL, CROPS, WOODS)


def with_a_factory(ground, yard=0.06):
    built = ground.copy()
    built[20:32, 20:32] = 0.75
    built[34:40, 20:32] = yard
    return built


def test_ground_that_did_not_change_looks_the_same_in_both_pictures():
    then, now = develop([FIELDS, with_a_factory(FIELDS)])
    assert then.dtype == np.uint8 and then.shape == FIELDS.shape
    assert np.array_equal(then[:20], now[:20])
    assert now[25, 25].min() > 240  # white halls


def test_a_little_haze_in_one_picture_is_taken_away():
    haze = np.array([0.007, 0.0085, 0.01])
    then, now = develop([FIELDS + haze, FIELDS])
    assert np.abs(then.astype(int) - now).max() <= 2


def test_red_earth_keeps_its_colour_when_something_dark_was_built():
    earth = land((0.22, 0.12, 0.05), (0.18, 0.10, 0.045))
    then, now = develop([earth, with_a_factory(earth)])
    assert np.abs(then[:20].astype(int) - now[:20]).max() <= 3


def test_a_desert_is_not_hazy_because_something_dark_was_built_there():
    """Its darkest cells are ten times as bright as a solar park. Only the little that haze can be is taken away."""
    sand = land(SAND)
    then, now = develop([sand, with_a_factory(sand, yard=0.01)])
    assert np.abs(then[:20].astype(int) - now[:20]).max() <= 20


@pytest.mark.parametrize("ground", [land(WOODS), FIELDS, land(SAND)], ids=["woods", "fields", "desert"])
def test_no_land_is_too_dark_or_too_bright_to_see_anything(ground):
    [picture] = develop([ground])
    assert 60 < np.median(picture @ [0.3, 0.59, 0.11]) < 205
    assert (picture == 255).all(axis=-1).mean() < 0.02


def test_a_wood_stays_darker_than_a_desert():
    [woods], [desert] = develop([land(WOODS)]), develop([land(SAND)])
    assert np.median(woods) < np.median(desert) - 40


def test_brighter_ground_is_brighter_in_the_picture_and_its_colour_does_not_turn():
    steps = np.linspace(0.01, 0.5, 60)[:, None, None] * np.array([1.0, 0.75, 0.5])
    [picture] = develop([np.broadcast_to(steps, (60, 60, 3)).astype(np.float32)])
    assert (np.diff(picture.astype(int), axis=0) >= 0).all()
    assert (picture[..., 0] >= picture[..., 1]).all() and (picture[..., 1] >= picture[..., 2]).all()


def test_a_picture_without_any_difference_is_no_reason_to_stop():
    [picture] = develop([np.full((60, 60, 3), 0.2, np.float32)])
    assert picture.std() == 0
