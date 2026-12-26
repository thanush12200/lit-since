import io
import json

import numpy as np
import pytest
from PIL import Image

from pipeline import mapfiles
from pipeline.mapfiles import AROUND, make_map, pack, pieces, shade, shrink, squeeze, tile
from pipeline.pictures import CELL, INDIA, Window, light


def picture(file):
    return np.asarray(Image.open(file).convert("L"))


def test_a_lone_lamp_stays_visible_when_the_picture_shrinks():
    value = np.zeros((8, 8))
    value[1, 6] = 16
    assert np.array_equal(shrink(value, 4), [[0, 4], [0, 0]])  # a plain average would leave 1


def test_evenly_lit_ground_keeps_its_light_when_the_picture_shrinks():
    assert np.array_equal(shrink(np.full((16, 24), 3.0), 8), np.full((2, 3), 3))


def test_cells_that_were_never_seen_are_dark():
    assert shrink(np.array([[np.nan, 2], [np.nan, np.nan]]), 2)[0, 0] == 1


def test_the_result_does_not_depend_on_how_many_rows_are_shrunk_at_once(monkeypatch):
    value = np.random.default_rng(2).uniform(0, 38, (64, 32)).astype(np.float16)
    whole = shrink(value, 4)
    monkeypatch.setattr(mapfiles, "STRIP", 8)
    assert np.array_equal(shrink(value, 4), whole)


def test_the_website_can_turn_grey_into_light_with_the_published_formula():
    value = np.array([0.05, 0.5, 1.3, 5, 12, 38])
    grey = shade(value).astype(float)
    assert 10 ** ((grey - 0.5) / 159.3) - 1 == pytest.approx(value, rel=0.02, abs=0.01)
    assert shade(np.array([0.0, 500.0])).tolist() == [0, 255]


def test_the_upper_half_is_the_light_then_and_the_lower_half_the_light_now():
    then, now = np.full((2, 3), 1.0), np.full((2, 3), 9.0)
    both = pack(then, now)
    assert both.shape == (4, 3) and both.dtype == np.uint8
    assert np.array_equal(both, np.vstack([shade(then), shade(now)]))


SMALL = Window(56320, 11776, 1024, 1024)


@pytest.fixture(scope="module")
def greys():
    """Two periods in which every block of 4 x 4 cells has its own light."""
    random = np.random.default_rng(3)
    steps = np.array([7, 13, 33, 61, 96, 166], np.uint8)
    return tuple(np.kron(random.choice(steps, (256, 256)), np.ones((4, 4), np.uint8)) for _ in range(2))


def test_a_tile_has_two_cells_of_its_neighbours_on_every_side(greys):
    then, now = map(light, greys)
    left, right = tile(then, now, 0, 0), tile(then, now, 0, 1)
    assert left.shape == (2 * 516, 516)
    assert np.array_equal(left[:, 512:516], right[:, 0:4])
    lower = left[516:]
    assert np.array_equal(lower[2:514, 2:514], shade(now[:512, :512]))
    assert np.array_equal(lower[514:516, 2:514], shade(now[512:514, :512]))


def test_a_tile_at_the_edge_of_the_map_has_a_dark_border(greys):
    corner = tile(*map(light, greys), 1, 1)
    assert not corner[514:516].any() and not corner[:, 514:].any()
    assert corner[:514, :514].any()


def test_a_file_gets_the_best_quality_that_fits_into_its_limit():
    noise = np.random.default_rng(4).integers(0, 256, (64, 64), np.uint8)
    roomy, tight = squeeze(noise, 100_000), squeeze(noise, 2500)
    assert len(tight) <= 2500 < len(roomy)
    loss = [np.abs(picture(io.BytesIO(file)).astype(int) - noise).mean() for file in (roomy, tight)]
    assert loss[0] < loss[1]
    assert squeeze(noise, len(tight)) == tight
    assert len(squeeze(noise, len(tight) + 500)) > len(tight)


def test_a_picture_that_cannot_be_made_small_enough_is_an_error():
    with pytest.raises(ValueError, match="100 bytes"):
        squeeze(np.random.default_rng(4).integers(0, 256, (64, 64), np.uint8), 100)


def test_the_pieces_cover_everything_around_india_once():
    seen = np.zeros((AROUND.height // 64, AROUND.width // 64), int)
    for piece in [*pieces(), INDIA]:
        assert piece.width * piece.height <= INDIA.width * INDIA.height
        assert all(edge % 64 == 0 for edge in (piece.column - AROUND.column, piece.row - AROUND.row))
        row, column = (piece.row - AROUND.row) // 64, (piece.column - AROUND.column) // 64
        seen[row : row + piece.height // 64, column : column + piece.width // 64] += 1
    assert (seen == 1).all()


def test_the_map_around_india_reaches_from_arabia_to_the_philippines():
    assert AROUND.west <= 40 and AROUND.east >= 125 and AROUND.north >= 60 and AROUND.south <= -15


@pytest.fixture(scope="module")
def work(tmp_path_factory, greys):
    """The light of both periods, as the step before leaves it."""
    folder = tmp_path_factory.mktemp("work")
    then, now = (grey.copy() for grey in greys)
    then[512:, 512:] = now[512:, 512:] = 13  # a tile of open sea
    now[512:, :512] = 13  # and one where the light went out
    (folder / "eras").mkdir()
    Image.fromarray(then).save(folder / "eras" / "early.png")
    Image.fromarray(now).save(folder / "eras" / "late.png")
    np.savez(folder / "eras" / "around.npz", early=np.full((256, 384), 0.8), late=np.full((256, 384), 0.9))
    nights = {"early": ["2012-01-23", "2014-12-25"], "late": ["2024-01-10", "2025-01-01", "2026-04-21"]}
    (folder / "eras" / "eras.json").write_text(json.dumps({**nights, "steady": {"factor": 1.25}}))
    return folder


@pytest.fixture(scope="module")
def site(tmp_path_factory, work):
    folder = tmp_path_factory.mktemp("site")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("LIT_WORK", str(work))
        patch.setenv("LIT_SITE", str(folder))
        patch.setattr(mapfiles, "QUALITIES", [100])
        patch.setattr(mapfiles, "LARGEST", dict.fromkeys(mapfiles.LARGEST, 10_000_000))
        patch.setattr(mapfiles, "INDIA", SMALL)
        patch.setattr(mapfiles, "AROUND", Window(SMALL.column - 1024, SMALL.row - 512, 3072, 2048))
        make_map()
    return folder / "map"


def test_the_list_of_files_describes_the_files(site):
    told = json.loads((site / "map.json").read_text())
    assert told["early"] == {"first": "2012-01-23", "last": "2014-12-25", "nights": 2}
    assert told["late"] == {"first": "2024-01-10", "last": "2026-04-21", "nights": 3}
    assert [entry["name"] for entry in told["pictures"]] == ["around", "india", "fine"]
    for entry in told["pictures"]:
        width, height = Image.open(site / entry["file"]).size
        assert (width, height) == (entry["width"], 2 * entry["height"])
        cells = {"around": 8, "india": 4, "fine": 2}[entry["name"]]
        assert (entry["east"] - entry["west"]) / entry["width"] == pytest.approx(cells * CELL)
        assert (entry["north"] - entry["south"]) / entry["height"] == pytest.approx(cells * CELL)


def test_tiles_without_light_are_left_out_and_listed(site):
    tiles = json.loads((site / "map.json").read_text())["tiles"]
    assert (tiles["columns"], tiles["rows"], tiles["size"], tiles["degrees"]) == (2, 2, 512, 2.25)
    assert tiles["empty"] == ["1-1"]
    assert sorted(file.name for file in (site / "tiles").iterdir()) == ["0-0.webp", "0-1.webp", "1-0.webp"]


def test_the_early_light_is_put_on_the_scale_of_today(site, work):
    halves = np.split(picture(site / "tiles" / "0-0.webp").astype(int), 2)
    for name, half, times in (("early", halves[0], 1.25), ("late", halves[1], 1)):
        grey = np.asarray(Image.open(work / "eras" / f"{name}.png"))
        assert np.abs(half[2:514, 2:514] - shade(light(grey[:512, :512]) * times)).mean() < 2


def test_the_rim_of_india_in_the_wide_picture_is_as_bright_as_in_its_own_picture(site):
    to_light = lambda grey: 10 ** ((grey.astype(float) - 0.5) / 159.3) - 1  # noqa: E731
    wide, india = picture(site / "around.webp"), picture(site / "india.webp")
    rim = wide[256 + 64 : 256 + 64 + 45, 128 : 128 + 64]  # the light now along the northern edge
    assert to_light(rim).mean() == pytest.approx(to_light(india[256 : 256 + 90, :128]).mean(), rel=0.02)


def test_the_wide_picture_is_dark_where_the_website_shows_india_in_its_own_picture(site):
    """The website blends the two over one degree. What lies deeper inside only makes the file larger."""
    then, now = np.split(picture(site / "around.webp"), 2)
    for half in (then, now):
        india = half[64 : 64 + 128, 128 : 128 + 128]
        rim = india.copy()
        rim[46:-46, 46:-46] = 255
        assert (india[48:-48, 48:-48] <= 1).all()  # 0, or what is left of the light beside it
        assert rim.min() > 0
