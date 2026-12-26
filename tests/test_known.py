"""The places in these tests are invented, apart from those in tests/known."""

import json

import numpy as np
import pytest
from PIL import Image

from pipeline import known
from pipeline.known import FIRST, compare, follow
from pipeline.pictures import INDIA, Window, to_grey

WINDOW = Window.around(20.0, 80.0, 60)


def place(opened="2018-06", kind="factory", name="Works", lat=20.0, lon=80.0):
    return {"name": name, "kind": kind, "lat": lat, "lon": lon, "opened": opened}


def years(*since):
    """What pipeline.years says about the places, in their order."""
    return {"lights": [{"id": FIRST + n, "since": one, "slowly": False} for n, one in enumerate(since)]}


def right(opened, since, kind="factory"):
    [row], _ = compare(follow_all(place(opened, kind)), years(since))
    return row["right"]


def follow_all(*places):
    return follow(list(places), to_grey(np.full((121, 121), 0.3)), WINDOW)


def test_a_place_is_followed_at_the_brightest_spot_near_it():
    light = np.full((121, 121), 0.3)
    light[52:55, 63:66] = 20
    [found] = follow([place()], to_grey(light), WINDOW)
    assert found["id"] == FIRST
    assert abs(found["x"] - 64) <= 3 and abs(found["y"] - 53) <= 3
    assert found["light"] > 0.7
    assert found["opened"] == "2018-06"


@pytest.mark.parametrize(
    ("since", "verdict"), [(2016, False), (2017, True), (2018, True), (2019, True), (2020, False), (None, False)]
)
def test_the_year_may_be_one_year_away_from_the_opening(since, verdict):
    assert right("2018-06", since) is verdict


def test_before_2012_is_wrong_for_a_new_place_and_right_for_an_old_town():
    assert right("2018-06", "before 2012") is False
    assert right("before 2012", "before 2012", "town") is True
    assert right("before 2012", 2013, "town") is False


def test_a_quiet_place_must_get_no_year():
    assert right(None, None, "forest") is True
    assert right(None, 2019, "desert") is False


@pytest.mark.parametrize(("wrong", "passed"), [(2, True), (3, False)])
def test_eight_of_ten_openings_have_to_be_right(wrong, passed):
    openings = [place(name=str(n)) for n in range(12)]
    since = [2010] * wrong + [2018] * (12 - wrong)
    assert compare(follow_all(*openings), years(*since))[1] is passed


def test_a_place_that_was_used_to_make_the_rule_does_not_judge_it():
    used = place(name="Used") | {"example": "The rule was tried on it."}
    openings = [place(name=str(n)) for n in range(10)]
    everything = follow_all(used, *openings)
    assert compare(everything, years(2018, *[2018] * 7, *[2010] * 3))[1] is False  # 7 of 10, and not 8 of 11
    rows, passed = compare(everything, years(2010, *[2018] * 8, *[2010] * 2))
    assert passed is True
    assert [row["name"] for row in rows if row["example"]] == ["Used"]


def test_one_wrong_quiet_place_or_old_town_is_too_many():
    openings = [place(name=str(n)) for n in range(10)]
    everything = [*openings, place(None, "forest"), place("before 2012", "town")]
    assert compare(follow_all(*everything), years(*[2018] * 10, None, "before 2012"))[1] is True
    assert compare(follow_all(*everything), years(*[2018] * 10, 2020, "before 2012"))[1] is False
    assert compare(follow_all(*everything), years(*[2018] * 10, None, None))[1] is False


def test_a_place_that_the_history_does_not_have_is_an_error_and_not_a_wrong_year():
    with pytest.raises(LookupError, match="Works"):
        compare(follow_all(place()), years())


def test_the_real_places_get_a_light_each(tmp_path, monkeypatch):
    monkeypatch.setenv("LIT_WORK", str(tmp_path))
    (tmp_path / "eras").mkdir()
    Image.fromarray(np.full((INDIA.height, INDIA.width), 9, np.uint8)).save(tmp_path / "eras" / "late.png")
    known.main([])
    made = json.loads((tmp_path / "known.json").read_text())
    assert [one["id"] for one in made["lights"]] == [FIRST + n for n in range(18)]
    assert made["lights"][7]["name"].startswith("Kia")
    assert [one["name"] for one in made["lights"] if one["example"]] == [made["lights"][7]["name"]]
    assert "OpenStreetMap" in made["credit"]
    (tmp_path / "history").mkdir()
    (tmp_path / "history" / "years.json").write_text(json.dumps(years(*[None] * 18)))
    assert known.main(["check"]) == 1  # nothing came on, so all openings are wrong
