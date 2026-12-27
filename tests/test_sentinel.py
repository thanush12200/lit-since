import io
import json
from datetime import date

import numpy as np
import pytest
import requests
from PIL import Image

from pipeline.pictures import NoAnswer
from pipeline.sentinel import CLOUD, Scene, Square, crop, metres, search

KIA = Square(14.1614, 77.6228)
HONDA = Square(23.3756, 72.0511)  # 5 km from the edge between zone 42 and zone 43
OLD = Scene("S2A_MSIL2A_20160110T051202_R019_T43PGR_20210530T080703", date(2016, 1, 10), 0, 3.2, 43)
NEW = Scene("S2B_MSIL2A_20260117T052059_R062_T43PGR_20260117T092011", date(2026, 1, 17), 1000, 0.0, 43)


class Server:
    """Answers like the Planetary Computer and remembers what it was asked."""

    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def request(self, method, url, timeout, **question):
        self.asked.append((method, url, question))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        reply = requests.Response()
        reply.status_code, reply._content = answer
        return reply


def png(steps, kind=4):
    """A picture as the server sends it: red, green, blue and the kind of ground of each cell."""
    steps = np.asarray(steps, np.uint8)
    file = io.BytesIO()
    Image.fromarray(np.dstack([steps, np.full(steps.shape[:2], kind, np.uint8)])).save(file, "PNG")
    return file.getvalue()


GROUND = np.arange(4 * 4 * 3).reshape(4, 4, 3)


def found(*scenes):
    features = [
        {
            "id": name,
            "properties": {
                "datetime": f"{day}T05:12:02.029000Z",
                "s2:processing_baseline": baseline,
                "eo:cloud_cover": 12.5,
            },
        }
        for name, day, baseline in scenes
    ]
    return 200, json.dumps({"type": "FeatureCollection", "features": features}).encode()


def test_a_position_in_metres_is_the_one_in_the_books():
    # The CN Tower, the example in Wikipedia's article on UTM
    assert metres(43.642567, -79.387139, 17) == pytest.approx((630084, 4833438), abs=2)
    assert metres(0, 75, 43) == pytest.approx((500_000, 0), abs=0.01)


def test_a_square_has_the_light_in_its_middle_and_the_edges_of_the_satellites_own_cells():
    west, south, east, north = KIA.box(43)
    assert (east - west, north - south) == (5000, 5000)
    assert all(edge % 10 == 0 for edge in KIA.box(43))
    x, y = metres(KIA.lat, KIA.lon, 43)
    assert abs((west + east) / 2 - x) <= 5 and abs((south + north) / 2 - y) <= 5


def test_near_the_edge_of_a_zone_there_is_a_second_map():
    """There the tiles of a zone end a few km before the zone does, and those of the next one go on."""
    assert KIA.zones == (43,)
    assert HONDA.zones == (43, 42)
    assert Square(20.0, 77.9).zones == (43, 44)


def test_a_place_that_no_tile_of_its_zone_covers_is_looked_for_in_the_next_one():
    server = Server(found(), found(("scene in zone 42", "2016-01-10", "02.01")))
    [scene] = search(HONDA, date(2016, 1, 1), date(2016, 3, 31), session=server)
    asked = [json.dumps(question["json"]) for _, _, question in server.asked]
    assert "32643" in asked[0] and "32642" in asked[1]
    assert scene.zone == 42

    server = Server((200, png(GROUND)))
    crop(scene, HONDA, 4, session=server)
    _, url, question = server.asked[0]
    assert ",".join(map(str, HONDA.box(42))) in url
    assert ("dst_crs", "EPSG:32642") in question["params"]


def test_a_place_that_its_own_zone_covers_is_not_looked_for_twice():
    server = Server(found(("scene in zone 43", "2016-01-10", "02.01")))
    [scene] = search(HONDA, date(2016, 1, 1), date(2016, 3, 31), session=server)
    assert scene.zone == 43


def test_a_search_gives_each_day_once_and_the_oldest_first():
    server = Server(
        found(
            ("late", "2016-02-09", "03.00"),
            ("early", "2015-12-24", "03.00"),
            ("the same pass in the next tile", "2015-12-24", "03.00"),
            ("first of the new ones", "2022-01-29", "04.00"),
            ("new", "2026-01-17", "05.11"),
        )
    )
    scenes = search(KIA, date(2015, 11, 1), date(2026, 3, 31), session=server)
    assert [(scene.id, scene.day.isoformat()) for scene in scenes] == [
        ("early", "2015-12-24"),
        ("late", "2016-02-09"),
        ("first of the new ones", "2022-01-29"),
        ("new", "2026-01-17"),
    ]
    # Since 2022 every value is stored 1000 higher
    assert [scene.zero for scene in scenes] == [0, 0, 1000, 1000]
    assert scenes[0].cloud == 12.5


def test_a_search_asks_for_scenes_that_hold_the_whole_square():
    server = Server(found())
    assert search(KIA, date(2015, 11, 1), date(2016, 3, 31), session=server) == []
    [(method, _, question)] = server.asked
    asked = json.dumps(question["json"])
    assert method == "POST"
    assert '"s_contains"' in asked and "32643" in asked and str(CLOUD) in asked
    assert "2015-11-01T00:00:00Z" in asked and "2016-03-31T23:59:59Z" in asked
    [ring] = question["json"]["filter"]["args"][0]["args"][1]["coordinates"]
    south, north = min(lat for _, lat in ring), max(lat for _, lat in ring)
    assert (north - south) * 111.2 == pytest.approx(5.0, abs=0.3)


def test_a_crop_is_the_light_that_the_ground_sends_back():
    server = Server((200, png(GROUND, kind=5)), (200, png(GROUND, kind=9)))
    ground, kinds = crop(OLD, KIA, 4, session=server)
    assert ground == pytest.approx(GROUND * 20 / 10_000)
    assert (kinds == 5).all()
    ground, kinds = crop(NEW, KIA, 4, session=server)
    assert ground == pytest.approx(GROUND * 20 / 10_000)
    assert (kinds == 9).all()

    old, new = (question["params"] for _, _, question in server.asked)
    assert ("item", OLD.id) in old and ("item", NEW.id) in new
    assert [value for key, value in old if key == "rescale"] == ["0,5100"] * 3 + ["0,255"]
    assert [value for key, value in new if key == "rescale"] == ["1000,6100"] * 3 + ["0,255"]
    assert server.asked[0][1].endswith("/780630,1564660,785630,1569660/4x4.png")


def test_a_crop_is_asked_for_again_after_an_error_a_cut_off_file_or_a_wrong_size():
    whole = png(GROUND)
    server = Server(
        requests.ConnectionError("gone"),
        (503, b"no memory free for this read"),
        (200, whole[:60]),
        (200, png(GROUND[:2])),
        (200, whole),
    )
    ground, _ = crop(OLD, KIA, 4, session=server, wait=0)
    assert ground.shape == (4, 4, 3)
    assert len(server.asked) == 5


def test_nothing_is_made_up_when_the_server_does_not_answer():
    with pytest.raises(NoAnswer, match="503"):
        crop(OLD, KIA, 4, session=Server((503, b"busy"), (503, b"busy")), tries=2, wait=0)
    with pytest.raises(NoAnswer, match="404"):
        search(KIA, date(2016, 1, 1), date(2016, 3, 1), session=Server((404, b"")), tries=1)


def test_an_error_does_not_tell_where_a_light_is():
    """Most lights have no name yet, and what an error says ends up in a log."""
    address = "/api/data/v1/item/bbox/780630,1564660,785630,1569660/4x4.png"
    gone = requests.ConnectionError(f"Max retries exceeded with url: {address}")
    for server in (Server(gone), Server((503, b"")), Server((200, b"nonsense"))):
        with pytest.raises(NoAnswer) as error:
            crop(OLD, KIA, 4, session=server, tries=1)
        assert not any(hint in str(error.value) for hint in ("780630", "1564660", "T43PGR", "14.16", "77.62"))
        assert error.value.__suppress_context__ or error.value.__context__ is None


@pytest.mark.network
def test_the_real_server_has_the_fields_where_a_factory_stands_today():
    [scene] = search(KIA, date(2016, 1, 10), date(2016, 1, 10))
    ground, kinds = crop(scene, KIA, 25)
    assert scene.id == OLD.id
    assert ground.shape == (25, 25, 3) and kinds.shape == (25, 25)
    red, _, blue = ground.reshape(-1, 3).mean(axis=0)
    assert red > 2 * blue  # the red earth of Anantapur
