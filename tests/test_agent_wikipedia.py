"""Wikipedia answers from a drawer in these tests."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import sleep

import pytest
import requests

from agent.wikipedia import PATIENCE, PAUSE, Wikipedia
from pipeline.proof import APART


class Clock:
    def __init__(self):
        self.now, self.slept = 100.0, []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(round(seconds, 1))
        self.now += seconds


class Session:
    """Gives these answers, one after the other: pages, or the number of an error."""

    def __init__(self, *answers, later="30"):
        self.answers, self.asked, self.later = list(answers), [], later

    def get(self, address, params, headers, timeout):
        assert headers["User-Agent"].startswith("lit-since/")
        assert "@" not in headers["User-Agent"]
        self.asked.append(params)
        answer = self.answers.pop(0)
        reply = requests.Response()
        reply.status_code = answer if isinstance(answer, int) else 200
        reply.headers["Retry-After"] = self.later
        reply.json = lambda: {"query": {"pages": answer}} if isinstance(answer, list) else answer
        return reply


@pytest.fixture
def wiki(tmp_path):
    def make(*answers, **more):
        session, clock = Session(*answers, **more), Clock()
        return Wikipedia(tmp_path / "wikipedia", session, clock, clock.sleep), session, clock

    return make


def page(title="Hill Steel", lat=20.0, lon=80.0, text="Hill Steel is a steel works in Virul. It opened in 2019.", **more):
    here = {"title": title, "extract": text, "index": 1, "description": "Steel works in India"}
    return here | {"coordinates": [{"lat": lat, "lon": lon}]} | more


def test_articles_near_a_place_come_with_their_first_words_and_the_nearest_first(wiki):
    far, near = page("Virul Fort", lat=20.04, text="It is an old fort."), page()
    here, session, _ = wiki([far, near])
    found = here.near(20, 80)
    assert [one["what"] for one in found] == [
        'article "Hill Steel", 0 km away. Wikipedia: Hill Steel is a steel works in Virul. It opened in 2019.',
        'article "Virul Fort", 4.4 km away. Wikipedia: It is an old fort.',
    ]
    assert session.asked[0]["ggsradius"] == 1000 * APART  # what is farther away proves nothing
    assert found[0]["link"] == "https://en.wikipedia.org/wiki/Hill_Steel"
    assert found[0]["spot"] == [20.0, 80.0]


def test_only_the_title_is_a_name_and_the_text_is_a_quote(wiki):
    (found,) = wiki([page()])[0].near(20, 80)
    assert (found["says"], found["quote"]) == ("Hill Steel", "Hill Steel is a steel works in Virul. It opened in 2019.")


def test_a_sentence_about_something_closed_is_left_out(wiki):
    text = "Hill Steel is a steel works in Virul. The air force has a station beside it. It opened in 2019."
    here = wiki([page(text=text)], [page(text=text)])[0]
    assert here.near(20, 80)[0]["quote"] == "Hill Steel is a steel works in Virul. It opened in 2019."
    assert here.read(20, 80, "Hill Steel", "station opened")[0]["quote"] == "It opened in 2019."


def test_an_article_about_something_closed_does_not_exist_for_us(wiki):
    by_text = page("Hill Point", text="Hill Point is a station of the air force. It opened in 2019.")
    by_title = page("Hill Naval Station", text="It opened in 2019.")
    assert [one["name"] for one in wiki([by_text, page(), by_title])[0].near(20, 80)] == ["Hill Steel"]
    assert [one["name"] for one in wiki([by_text, page(), by_title])[0].search(20, 80, "hill")] == ["Hill Steel"]
    for secret in (by_text, by_title):
        with pytest.raises(LookupError, match="no article"):
            wiki([secret])[0].read(20, 80, secret["title"], "opened")


def test_a_search_gives_the_best_fit_first_and_says_how_far_away_it_is_when_that_is_known(wiki):
    second, first = page("Virul", index=2) | {"coordinates": []}, page(index=1, lat=21.0)
    here, session, _ = wiki([second, first])
    assert [(one["name"], one["km"]) for one in here.search(20, 80, "steel Virul")] == [
        ("Hill Steel", 111.2),
        ("Virul", None),
    ]
    assert here.search(20, 80, "steel Virul")[1]["spot"] is None
    assert session.asked[0]["gsrsearch"] == "steel Virul"


def test_reading_gives_the_sentences_with_these_words(wiki):
    text = "It belongs to Dale Steel Ltd.\n== When it opened ==\nIt opened in 2019. Dr. Rao cut the ribbon. It rains there."
    (record,) = wiki([page(text=text)])[0].read(20, 80, "Hill Steel", "opened ribbon")
    said = "It opened in 2019. ... Dr. Rao cut the ribbon."
    assert record["what"] == f'article "Hill Steel", 0 km away. Wikipedia: {said}'
    assert (record["name"], record["km"]) == ("Hill Steel", 0.0)


def test_a_reader_learns_whether_the_article_is_missing_or_only_the_words(wiki):
    with pytest.raises(LookupError, match='no article "Nothing"'):
        wiki([{"title": "Nothing", "missing": True}])[0].read(20, 80, "Nothing", "opened")
    with pytest.raises(LookupError, match='article "Hill Steel" has no sentence with these words'):
        wiki([page()])[0].read(20, 80, "Hill Steel", "elephants")


def test_villages_towns_and_districts_nearby_are_left_out(wiki):
    texts = {
        "Virul": "Virul is a village in Wardha district of Maharashtra. It has a steel works.",
        "Arvi": "Arvi (also Arwi) is a small market town and a tehsil in Wardha district.",
        "Wardha": "Wardha is one of the oldest cities in Vidarbha.",
        "Wardha district": "Wardha district is one of the thirty-six districts of the Indian state of Maharashtra.",
        "Arvi (block)": "Arvi is a community development block that forms an administrative division.",
    }
    pages = [page(title, text=text) for title, text in texts.items()]
    assert [one["name"] for one in wiki([*pages, page()])[0].near(20, 80)] == ["Hill Steel"]


def test_no_article_nearby_is_an_answer_too(wiki):
    assert wiki({"batchcomplete": True})[0].near(20, 80) == []


def test_an_article_that_was_deleted_is_not_among_the_finds(wiki):
    found = wiki([page(), {"title": "Deleted", "missing": True}])[0].search(20, 80, "steel")
    assert [one["name"] for one in found] == ["Hill Steel"]


def test_the_same_question_is_asked_only_once(wiki, tmp_path):
    here, session, _ = wiki([page()])
    assert here.near(20, 80) == here.near(20, 80)
    assert len(session.asked) == 1
    again = Wikipedia(tmp_path / "wikipedia", Session())
    assert again.near(20, 80)[0]["name"] == "Hill Steel"


def test_between_two_questions_is_a_pause(wiki):
    assert 60 / PAUSE < 10  # Wikipedia lets strangers ask ten times a minute
    here, _, clock = wiki([page()], [page()])
    here.near(20, 80)
    clock.now += 2
    here.near(21, 80)
    assert clock.slept == [PAUSE - 2]


def test_a_refusal_is_respected_once_and_then_it_is_an_answer(wiki):
    here, session, clock = wiki(429, [page()])
    assert here.near(20, 80)[0]["name"] == "Hill Steel"
    assert clock.slept == [30]
    here, session, _ = wiki(429, 429, [page()])
    with pytest.raises(LookupError, match="Wikipedia does not answer now"):
        here.near(21, 80)
    assert len(session.asked) == 2


def test_after_a_refusal_the_pause_is_never_shorter_than_usual(wiki):
    here, _, clock = wiki(429, [page()], later="1")
    here.near(20, 80)
    assert clock.slept == [PAUSE]


def test_who_is_sent_away_for_long_does_not_come_back_early(wiki):
    here, session, clock = wiki(429, [page()], later=str(PATIENCE + 1))
    for _ in range(2):
        with pytest.raises(LookupError, match="does not answer now"):
            here.near(20, 80)
    assert (len(session.asked), clock.slept) == (1, [])
    clock.now += PATIENCE + 1
    assert here.near(20, 80)[0]["name"] == "Hill Steel"


def test_several_programs_at_once_ask_one_after_the_other(tmp_path):
    inside, most = [], []

    class Slow(Session):
        def get(self, *all, **more):
            inside.append(1)
            most.append(len(inside))
            sleep(0.01)
            inside.pop()
            return super().get(*all, **more)

    clock = Clock()
    here = Wikipedia(tmp_path, Slow(*[[page()]] * 4), clock, clock.sleep)
    with ThreadPoolExecutor(4) as many:
        list(many.map(lambda lat: here.near(lat, 80), (20, 21, 22, 23)))
    assert max(most) == 1
    assert clock.slept == [PAUSE] * 3


def test_an_answer_that_was_not_written_to_the_end_is_not_kept(wiki, tmp_path, monkeypatch):
    here = wiki([page()], [page()])[0]
    with monkeypatch.context() as broken:
        broken.setattr(Path, "replace", lambda *_: (_ for _ in ()).throw(OSError("the disk is full")))
        with pytest.raises(OSError, match="full"):
            here.near(20, 80)
    assert not list((tmp_path / "wikipedia").glob("*.json"))
    assert here.near(20, 80)[0]["name"] == "Hill Steel"


def test_a_search_that_is_too_busy_is_not_kept_as_an_answer(wiki):
    busy = {"error": {"code": "cirrussearch-too-busy-error", "info": "Search is currently too busy."}}
    here, _, _ = wiki(busy, busy, [page()])
    with pytest.raises(LookupError, match="does not answer"):
        here.search(20, 80, "steel")
    assert here.search(20, 80, "steel")[0]["name"] == "Hill Steel"
