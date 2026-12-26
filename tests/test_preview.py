import json

import numpy as np
import pytest

from pipeline.mapfiles import pack, squeeze
from pipeline.preview import draw, read


def test_new_light_is_white_old_light_is_amber_and_dark_ground_stays_dark():
    then, now = np.array([[0.1, 12.0, 0.3]]), np.array([[12.0, 12.0, 0.3]])
    new, old, ground = np.asarray(draw(then, now)).astype(int)[0]
    assert new.min() > 150 and new.max() - new.min() < 60
    assert old[0] > 150 and old[2] < 40
    assert ground.max() < 20


def test_light_that_was_lost_is_not_drawn_brighter_than_the_light_now():
    lost, steady = np.asarray(draw(np.array([[20.0, 3.0]]), np.array([[3.0, 3.0]])))[0]
    assert np.array_equal(lost, steady)


@pytest.fixture
def folder(monkeypatch, tmp_path):
    monkeypatch.setenv("LIT_SITE", str(tmp_path))
    (tmp_path / "map" / "tiles").mkdir(parents=True)
    return tmp_path / "map"


def test_a_box_is_cut_out_of_a_picture(folder):
    now = np.ones((30, 40))
    now[10:20, 30:40] = 9
    (folder / "india.webp").write_bytes(squeeze(pack(np.zeros((30, 40)), now), 100_000))
    entry = {
        "name": "india",
        "file": "india.webp",
        "west": 70,
        "north": 30,
        "east": 74,
        "south": 27,
        "width": 40,
        "height": 30,
    }
    (folder / "map.json").write_text(json.dumps({"pictures": [entry]}))
    then, now = read((73, 28, 74, 29), "india")
    assert now.shape == (10, 10) and now.mean() == pytest.approx(9, rel=0.05) and then.max() < 0.3


def test_a_box_across_tiles_is_joined_without_their_borders(folder):
    size = 64
    for column, value in ((0, 2.0), (1, 8.0)):
        half = np.full((size + 4, size + 4), 30.0)  # the border would show as a bright line
        half[2:-2, 2:-2] = value
        (folder / "tiles" / f"0-{column}.webp").write_bytes(squeeze(pack(half, half), 100_000))
    tiles = {
        "folder": "tiles",
        "size": size,
        "columns": 3,
        "rows": 1,
        "west": 70,
        "north": 30,
        "degrees": 2,
        "empty": ["0-2"],
    }
    (folder / "map.json").write_text(json.dumps({"pictures": [], "tiles": tiles}))
    _, now = read((71, 28.5, 75, 29.5), "tiles")
    assert now.shape == (32, 128)
    assert now[:, :28] == pytest.approx(2, rel=0.2) and now[:, 40:90] == pytest.approx(8, rel=0.2)
    assert now.max() < 14 and now[:, 100:].max() < 0.5
