from datetime import date

import numpy as np
import pytest

from pipeline import middle, steady
from pipeline.pictures import Window, to_grey
from pipeline.steady import growth, steady_factor


def lamps(seed=5):
    random = np.random.default_rng(seed)
    return np.exp(random.uniform(np.log(0.3), np.log(30), (200, 200))), random


def test_noise_alone_is_not_growth():
    value, random = lamps()
    then, now = (value * random.lognormal(0, 0.2, value.shape) for _ in range(2))
    assert growth(then, now) == pytest.approx(1, abs=0.02)


def test_growth_is_the_ratio_of_most_cells_and_not_of_a_new_suburb():
    value, _ = lamps()
    now = value * 1.2
    now[:20] *= 4
    assert growth(value, now) == pytest.approx(1.2, abs=0.01)


def test_dark_ground_and_cells_at_the_upper_limit_do_not_count():
    then, now = np.full((10, 10), 5.0), np.full((10, 10), 5.0)
    then[:4], now[:4] = 0.2, 0.4
    then[4:8], now[4:8] = 20, 38.2
    now[9] = np.nan
    assert growth(then, now) == 1


def test_the_factor_is_the_middle_of_all_places(monkeypatch):
    monkeypatch.setattr(steady, "PLACES", {"one": (35, 135), "two": (40, -3), "three": (33, -84)})
    today = {Window.around(35, 135, 128): 2.0, Window.around(40, -3, 128): 0.5, Window.around(33, -84, 128): 1.1}

    def picture(night, window):
        random = np.random.default_rng(night.toordinal())
        value = 10 * (today[window] if night.year > 2020 else 1)
        return to_grey(value + random.uniform(-0.5, 0.5, (window.height, window.width)))

    monkeypatch.setattr(middle, "get", picture)
    early, late = [date(2012, 2, day) for day in (1, 9, 17)], [date(2024, 2, day) for day in (1, 9, 17)]
    told = steady_factor(early, late)
    assert told["factor"] == pytest.approx(1.1, abs=0.02)
    assert told["places"] == pytest.approx({"one": 2, "two": 0.5, "three": 1.1}, abs=0.03)
