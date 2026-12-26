import json
from datetime import date

import numpy as np
import pytest
from PIL import Image

from pipeline import eras, mapfiles, middle
from pipeline.eras import agreement, make_around, make_light, make_proof, proof
from pipeline.middle import EARLY, LATE, NIGHTS, choose
from pipeline.pictures import CELL, NoPicture, Window, light


def test_agreement_counts_the_cells_that_only_one_half_calls_new():
    #     new for both, for the first only, second is not sure, old for both, dark until today
    first = np.array([[0.4, 0.4, 0.4, 1.4, 0.4]])
    second = np.array([[0.4, 0.9, 0.7, 1.4, 0.4]])
    now = np.array([[1.4, 1.4, 1.4, 1.4, 0.4]])
    for halves in ([(first, now), (second, now)], [(second, now), (first, now)]):
        result = agreement(first, now, halves)
        assert result["bright_cells"] == 4
        assert result["dark_then"] == 0.75
        assert result["halves_disagree"] == 0.25


def test_a_half_that_sees_no_light_now_disagrees_too():
    then, now, other = np.array([[0.4, 0.4]]), np.array([[1.4, 1.4]]), np.array([[1.4, 0.7]])
    assert agreement(then, now, [(then, now), (then, other)])["halves_disagree"] == 0.5


def test_new_light_is_a_share_of_the_light_and_lost_light_does_not_reduce_it():
    then, now = np.array([[1.0, 20.0, np.nan]]), np.array([[10.0, 5.0, 0.1]])
    result = agreement(then, now, [(then, now), (then, now)])
    assert result["new_light"] == pytest.approx((10 - 1 + 0.1) / (10 + 5 + 0.1), abs=0.001)


def test_the_early_light_can_be_put_on_the_scale_of_today():
    then, now = np.array([[0.45]]), np.array([[1.5]])
    plain, scaled = (agreement(then, now, [(then, now)] * 2, times) for times in (1, 1.2))
    assert (plain["dark_then"], scaled["dark_then"]) == (1, 0)
    assert scaled["new_light"] == pytest.approx((1.5 - 0.45 * 1.2) / 1.5, abs=0.001)


def test_the_halves_are_put_on_the_scale_of_today_too():
    then, now = np.array([[0.65]]), np.array([[1.5]])
    halves = [(np.array([[0.45]]), now), (np.array([[0.85]]), now)]
    plain, scaled = (agreement(then, now, halves, times) for times in (1, 1.2))
    assert (plain["halves_disagree"], scaled["halves_disagree"]) == (1, 0)


def test_the_proof_says_so_when_two_halves_disagree_about_too_many_cells():
    box = {"bright_cells": 72831, "dark_then": 0.54, "new_light": 0.73, "halves_disagree": 0.0011}
    measured = {"Bihar": box, "Tamil Nadu": {**box, "halves_disagree": 0.0123}}
    drawn = {name: {**box, "new_light": 0.7} for name in measured}
    good, bad = proof({"measured": measured, "drawn": drawn}).splitlines()
    assert "Bihar" in good and "0.11% of 72,831" in good and "54%" in good and "70%" in good
    assert "1.23%" in bad
    assert ("too many" in good, "too many" in bad) == (False, True)


def test_the_light_of_both_periods_is_written_with_its_nights_and_its_proof(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("LIT_WORK", str(tmp_path))
    window = Window(56320, 11776, 64, 48)
    empty = choose(EARLY)[3]

    def picture(night, window):
        if night == empty:
            raise NoPicture("empty")
        greys = np.array([29, 33] if night.year < 2020 else [96, 98], np.uint8)
        return np.random.default_rng(night.toordinal()).choice(greys, (window.height, window.width))

    monkeypatch.setattr(middle, "get", picture)
    monkeypatch.setattr(eras, "BOXES", {"half": (window.west, window.south, window.west + 32 * CELL, window.north)})
    monkeypatch.setattr(eras, "steady_factor", lambda early, late: {"factor": 1.5, "nights": len({*early, *late})})
    for name in ("early", "late"):
        make_light(name, window)
    told = make_proof(window)
    assert told == json.loads((tmp_path / "eras" / "eras.json").read_text())
    for name, years, greys in (("early", EARLY, {29, 33}), ("late", LATE, {96, 98})):
        got = np.asarray(Image.open(tmp_path / "eras" / f"{name}.png"))
        assert got.shape == (48, 64) and set(np.unique(got)) <= greys
        assert len(told[name]) > 1.5 * NIGHTS and str(empty) not in told[name]
        assert {date.fromisoformat(night).year for night in told[name]} == {*years}
        assert len(told["spread"][name]) == NIGHTS and {*told["spread"][name]} < {*told[name]}
    assert told["steady"]["nights"] == 2 * NIGHTS  # small pictures of far places are loaded for this alone
    assert told["measured"]["half"]["bright_cells"] == 48 * 32
    assert told["measured"]["half"]["halves_disagree"] == 0
    assert told["measured"]["half"]["new_light"] > told["drawn"]["half"]["new_light"] > 0.7
    assert sorted(file.name for file in (tmp_path / "eras").iterdir()) == ["early.png", "eras.json", "late.png"]
    assert proof(told) in capsys.readouterr().out


def test_villages_lit_on_every_other_night_are_reported_by_the_proof(monkeypatch, tmp_path):
    monkeypatch.setenv("LIT_WORK", str(tmp_path))
    window = Window(56320, 11776, 16, 16)
    nights = {years: [date(years[0], 1, day) for day in range(1, 13)] for years in (EARLY, LATE)}
    greys = {EARLY[0]: (29, 45), LATE[0]: (96, 98)}  # 0.45 and 0.85 nW then, always bright now
    monkeypatch.setattr(eras, "pick", lambda years, window: (nights[years], nights[years]))
    monkeypatch.setattr(middle, "get", lambda night, window: np.full((16, 16), greys[night.year][night.day % 2], np.uint8))
    monkeypatch.setattr(eras, "steady_factor", lambda early, late: {"factor": 1.0})
    monkeypatch.setattr(eras, "BOXES", {"whole": (window.west, window.south, window.east, window.north)})
    for name in ("early", "late"):
        make_light(name, window)
    assert make_proof(window)["measured"]["whole"]["halves_disagree"] == 1


def test_the_light_around_india_is_put_together_from_pieces_in_their_right_places(monkeypatch, tmp_path):
    monkeypatch.setenv("LIT_WORK", str(tmp_path))
    (tmp_path / "eras").mkdir()
    nights = {name: [str(night) for night in choose(years)] for name, years in (("early", EARLY), ("late", LATE))}
    (tmp_path / "eras" / "eras.json").write_text(json.dumps({"spread": nights}))
    around, india = Window(56320 - 128, 11776 - 64, 512, 256), Window(56320, 11776, 256, 128)
    for module in (mapfiles, eras):
        monkeypatch.setattr(module, "AROUND", around)
    monkeypatch.setattr(mapfiles, "INDIA", india)
    lamp = Window(around.column + 400, around.row + 40, 8, 8)  # in the north-east, outside India
    asked = set()

    def picture(night, window):
        asked.add(night)
        grey = np.random.default_rng(night.toordinal()).choice(np.array([7, 13], np.uint8), (window.height, window.width))
        row, column = lamp.row - window.row, lamp.column - window.column
        if 0 <= row < window.height and 0 <= column < window.width:
            grey[row : row + 8, column : column + 8] = 166 if night.year < 2020 else 212
        return grey

    monkeypatch.setattr(middle, "get", picture)
    make_around()
    with np.load(tmp_path / "eras" / "around.npz") as wide:
        for name, value in (("early", light(166)), ("late", light(212))):
            assert wide[name].shape == (32, 64)
            assert wide[name][5, 50] == pytest.approx(value, rel=0.01)
            assert np.count_nonzero(wide[name] > 1) == 1
            assert not wide[name][8:24, 16:48].any()  # India itself comes from more nights
    assert len(asked) == 12 and {night.year for night in asked} == {*EARLY, *LATE}
