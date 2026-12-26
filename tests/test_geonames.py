import io
import zipfile

import pytest
import requests

from pipeline.geonames import places


def row(number, name, plain, lat, lon, kind="P", code="PPL", people=0):
    columns = [number, name, plain, "", lat, lon, kind, code, "IN", "", "19", "", "", "", people, "", "", "", "2026-01-01"]
    return "\t".join(map(str, columns))


def spelling(number, language, name):
    return "\t".join(["1", str(number), language, name, "", "", "", "", "", ""])


def zipped(*lines):
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w") as archive:
        archive.writestr("readme.txt", "about")
        archive.writestr("IN.txt", "\n".join(lines) + "\n")
    return file.getvalue()


class Shelf:
    def __init__(self, **files):
        self.files, self.asked = files, []

    def get(self, url, timeout):
        self.asked.append(url)
        reply = requests.Response()
        reply.status_code, reply._content = self.files["names" if "alternate" in url else "places"]
        return reply


@pytest.fixture
def shelf():
    return Shelf(
        places=(
            200,
            zipped(
                row(1, "Hosanagarā", "Hosanagara", 15.25, 76.5, people=120000),
                row(2, "Quarter", "Quarter", 15.26, 76.5, code="PPLX", people=9000),
                row(3, "Ruin", "Ruin", 15.3, 76.5, code="PPLQ", people=7000),
                row(4, "Hill", "Hill", 15.3, 76.6, kind="T", code="HLL"),
            ),
        ),
        names=(
            200,
            zipped(
                spelling(1, "en", "Newpet"),
                spelling(1, "", "Hosanagarā"),
                spelling(1, "", "Old Fort"),
                spelling(1, "ru", "Khosanagara"),
                spelling(1, "", "ಹೊಸನಗರ"),
                spelling(1, "link", "https://example.org"),
            ),
        ),
    )


def test_inhabited_places_come_with_their_people_and_english_spellings(shelf, tmp_path):
    found = {place["id"]: place for place in places(tmp_path, shelf)}
    assert set(found) == {1, 2}
    assert found[1] == {
        "id": 1,
        "name": "Hosanagara",
        "other": ["Newpet", "Old Fort"],
        "lat": 15.25,
        "lon": 76.5,
        "people": 120000,
        "quarter": False,
    }
    assert found[2]["quarter"] is True


def test_the_files_are_downloaded_once(shelf, tmp_path):
    places(tmp_path, shelf)
    places(tmp_path, shelf)
    assert len(shelf.asked) == 2


def test_a_failed_download_is_not_kept(tmp_path):
    with pytest.raises(requests.HTTPError):
        places(tmp_path, Shelf(places=(503, b"busy"), names=(503, b"busy")))
    assert not list(tmp_path.glob("*.zip"))
