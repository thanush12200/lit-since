import json

import pytest
import requests

from pipeline.wikidata import look_up, sensitive, towns


def row(item, what, text, geonames="", lang=""):
    found = {"item": f"http://www.wikidata.org/entity/{item}", "what": what, "text": text}
    found |= {"geonames": geonames} if geonames else {}
    found |= {"lang": lang} if lang else {}
    return {key: {"value": value} for key, value in found.items()}


NEWPET = [
    row("Q1", "label", "Hosanagar", "11", "en"),
    row("Q1", "label", "ಹೊಸನಗರ", "11", "kn"),
    row("Q1", "label", "होसनगर", "11", "hi"),
    row("Q1", "other", "Newpet", "11", "en"),
    row("Q1", "place", "Point(76.4 15.2667)", "11"),
]


class Service:
    """Answers like the public query service and remembers the questions."""

    def __init__(self, *answers):
        self.answers, self.questions, self.headers = list(answers), [], []

    def post(self, url, data, headers, timeout):
        self.questions.append(data["query"])
        self.headers.append(headers)
        answer = self.answers.pop(0)
        reply = requests.Response()
        reply.status_code, content = answer if isinstance(answer, tuple) else (200, answer)
        reply._content = json.dumps({"results": {"bindings": content}}).encode()
        return reply


def test_names_and_the_place_are_found_by_geonames_number(tmp_path):
    service = Service(NEWPET)
    found = look_up(["11"], tmp_path, session=service, wait=0)
    assert found == {
        "Q1": {
            "geonames": ["11"],
            "english": "Hosanagar",
            "kannada": "ಹೊಸನಗರ",
            "hindi": "होसनगर",
            "other": ["Newpet"],
            "lat": 15.2667,
            "lon": 76.4,
        }
    }
    assert '"11"' in service.questions[0]


def test_an_item_can_be_asked_for_by_its_own_number(tmp_path):
    service = Service([row("Q7", "label", "Seatpur", lang="en")])
    assert look_up(["Q7"], tmp_path, session=service, wait=0)["Q7"]["english"] == "Seatpur"
    assert "wd:Q7" in service.questions[0]


def test_answers_are_kept_and_only_new_numbers_are_asked_for(tmp_path):
    look_up(["11", "12"], tmp_path, session=Service(NEWPET), wait=0)  # nothing is known about 12
    again = Service([row("Q3", "label", "Third", "13", "en")])
    found = look_up(["11", "12", "13"], tmp_path, session=again, wait=0)
    assert set(found) == {"Q1", "Q3"}
    assert len(again.questions) == 1
    assert '"13"' in again.questions[0] and '"12"' not in again.questions[0]
    look_up(["Q1", "Q3"], tmp_path, session=Service(), wait=0)  # known already, under their other numbers


def test_many_numbers_are_asked_in_few_requests_that_say_who_asks(tmp_path):
    service = Service(NEWPET, [], [])
    look_up([str(number) for number in range(1100)], tmp_path, session=service, wait=0)
    assert len(service.questions) == 3
    assert all(headers["User-Agent"].startswith("lit-since") for headers in service.headers)


def test_a_busy_service_is_asked_again_and_a_broken_one_is_an_error(tmp_path):
    busy = Service((429, []), NEWPET)
    assert "Q1" in look_up(["11"], tmp_path / "a", session=busy, wait=0)
    with pytest.raises(requests.HTTPError):
        look_up(["11"], tmp_path / "b", session=Service(*[(500, [])] * 4), wait=0)


def test_sensitive_sites_are_asked_for_once(tmp_path):
    def site(kind, place):
        return {
            "item": {"value": "http://www.wikidata.org/entity/Q5"},
            "kind": {"value": f"http://www.wikidata.org/entity/{kind}"},
            "place": {"value": place},
        }

    service = Service([site("Q695850", "Point(80.5 20.25)"), site("Q40357", "Point(81 21)")])
    expected = [
        {"why": "military land", "lat": 20.25, "lon": 80.5},
        {"why": "a prison", "lat": 21.0, "lon": 81.0},
    ]
    assert sensitive(tmp_path, session=service) == expected
    assert sensitive(tmp_path, session=service) == expected
    assert len(service.questions) == 1


def test_towns_are_asked_for_once_and_an_unknown_position_is_none(tmp_path):
    def town(number, name, place, kind="Q3957"):
        return {
            "item": {"value": f"http://www.wikidata.org/entity/{number}"},
            "kind": {"value": f"http://www.wikidata.org/entity/{kind}"},
            "name": {"value": name},
            "place": {"value": place},
        }

    unknown = "http://www.wikidata.org/.well-known/genid/a56c24b3835f1bd9f8e51e9383465b4b"
    halepur = ("Q8", "Halepur", "Point(75.99 13.2)")
    both = [town(*halepur), town(*halepur, kind="Q16830604")]  # a town and a census town
    service = Service([*both, town("Q9", "Lostpur", unknown), town("Q7", "Newpur", "Point(76 13)")])
    expected = [
        {"wikidata": "Q8", "name": "Halepur", "census": True, "lat": 13.2, "lon": 75.99},
        {"wikidata": "Q7", "name": "Newpur", "census": False, "lat": 13.0, "lon": 76.0},
    ]
    assert towns(tmp_path, session=service) == expected
    assert towns(tmp_path, session=service) == expected
    assert len(service.questions) == 1
