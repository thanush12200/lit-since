"""Which lights are in the test is chance, and everybody can repeat it."""

import json
import random

import pytest

pytest.importorskip("mcp", reason="needs the extra 'agent'")

from agent import draw as drawing
from agent.draw import LOCKED, TUNING, draw


def lights(count):
    return [
        {"id": number, "lat": 20.0, "lon": 80.0, "since": 2019, "slowly": False, "came": None, "name": f"Works {number}"}
        for number in range(1, count + 1)
    ]


def test_twenty_to_learn_from_and_forty_that_count():
    drawn = draw(lights(119))
    assert [one["part"] for one in drawn].count("tuning") == TUNING == 20
    assert [one["part"] for one in drawn].count("locked") == LOCKED == 40
    assert len({one["id"] for one in drawn}) == 60


def test_the_draw_can_be_repeated_and_the_order_of_the_lights_does_not_matter():
    mixed = random.Random(5).sample(lights(119), 119)
    assert draw(lights(119)) == draw(mixed)
    assert [one["id"] for one in draw(lights(119))] != list(range(1, 61))


def test_of_several_lights_of_the_same_road_only_one_can_be_drawn():
    same = [tuple(range(1, 60)), (100, 101)]
    drawn = {one["id"] for one in draw(lights(119), same)}
    assert len(drawn & set(same[0])) <= 1
    assert len(drawn & set(same[1])) <= 1
    assert len(drawn) == 60


def test_nobody_draws_again_until_the_places_suit_them(tmp_path, monkeypatch):
    monkeypatch.setattr(drawing, "PLACES", tmp_path / "places.json")
    monkeypatch.setattr(drawing, "named", lambda: (lights(119), {}))
    drawing.main()
    before = (tmp_path / "places.json").read_text()
    monkeypatch.setattr(drawing, "named", lambda: (lights(80), {}))
    with pytest.raises(SystemExit, match="drawn once"):
        drawing.main()
    assert (tmp_path / "places.json").read_text() == before
    assert [one["id"] for one in json.loads(before)["places"]][:5] == [119, 82, 21, 91, 69]  # with our seed


def test_too_few_lights_are_an_error():
    with pytest.raises(ValueError, match="59 are not enough"):
        draw(lights(59))


def test_a_place_does_not_give_its_name_away_and_waits_for_the_accepted_ones():
    place = draw(lights(60))[0]
    assert set(place) == {"id", "lat", "lon", "since", "slowly", "came", "part", "accepted"}
    assert place["accepted"] == []
