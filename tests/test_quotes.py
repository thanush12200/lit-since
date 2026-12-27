"""The pages and the papers in these tests are invented."""

import io
import shutil

import pytest
import requests

from pipeline import quotes
from pipeline.quotes import check, says, text_of

PAGE = "https://paper.example/news/1"


class Broken(io.BytesIO):
    """A page whose connection breaks in the middle."""

    def read(self, *_):
        raise requests.exceptions.ChunkedEncodingError


class Web:
    """Pages by their addresses. Everything else does not exist."""

    def __init__(self, **pages):
        self.pages, self.asked, self.slept = {PAGE: pages.pop("page", "")} | pages, [], []

    def get(self, url, **_):
        self.asked.append(url)
        found = self.pages.get(url, 404)
        if isinstance(found, Exception):
            raise found
        reply = requests.Response()
        reply.status_code = found if isinstance(found, int) else 200
        reply.headers["content-type"] = "text/html; charset=utf-8"
        reply.raw = found if isinstance(found, io.BytesIO) else io.BytesIO(str(found).encode())
        return reply


def said(quote, page="", url=PAGE, **pages):
    web = Web(page=page, **pages)
    answer = {"id": 100_007, "name": "Works", "sources": [{"url": url, "quote": quote}]}
    return check([answer], web, sleep=web.slept.append).get("100007 Works", [])


ARTICLE = """<html><head><title>News</title><script>var x = "The works closed."</script></head>
<body><p>The first cars left the <b>factory</b> at Village&nbsp;on
Thursday, said the company\u2019s chief.</p><p>It cost Rs. 1,000&#8211;1,200 crore.</p></body></html>"""


# --- finding a quote ---


@pytest.mark.parametrize(
    "quote",
    [
        "The first cars left the factory at Village on Thursday",
        "said the company's chief.",
        "said the company\u2019s chief.",
        "It cost Rs. 1,000-1,200 crore.",
        "the first cars left",  # headlines are often in capitals
    ],
)
def test_spaces_quotation_marks_and_hyphens_may_look_different(quote):
    assert said(quote, ARTICLE) == []


@pytest.mark.parametrize("quote", ["The first car left the factory", "The works closed.", "It cost Rs. 1,000 crore."])
def test_every_word_has_to_be_there_and_scripts_are_not_the_page(quote):
    assert said(quote, ARTICLE) == ["source 1: the page does not say this"]


def test_three_dots_stand_for_words_that_are_left_out():
    table = "<table><tr><td>Start of mining</td><td>Block 7</td><td>28.02.2018</td></tr></table>"
    assert said("Start of mining \u2026 28.02.2018", table) == []
    assert said("28.02.2018 \u2026 Start of mining", table) == ["source 1: the page does not say this"]
    assert said("Start of mining \u2026 1.3.2018", table) == ["source 1: the page does not say this"]


def test_three_dots_do_not_join_what_stands_in_different_parts_of_a_page():
    row, much = "<p>Start of mining</p>", "<p>Other things.</p>" * 40
    assert said("Start of mining \u2026 28.02.2018", f"{row}{much}<p>28.02.2018</p>") == [
        "source 1: the page does not say this"
    ]
    assert said("Start of mining \u2026 28.02.2018", f"{row}{much}{row}<p>28.02.2018</p>") == []


def test_an_article_that_the_page_keeps_for_search_engines_counts():
    hidden = (
        r'<script type="application/ld+json">{"articleBody": "Cars are built here.\nThe \"first\" one was red."}</script>'
    )
    assert said('The "first" one was red.', hidden) == []


def test_tags_and_coded_letters_in_such_an_article_are_read_as_well():
    hidden = (
        r'<script type="application/ld+json">{"articleBody": "<p>The company\u2019s <b>first<\/b> car '
        r'\u003ci\u003ewas\u003c/i\u003e red &amp; small.<\/p>"}</script>'
    )
    assert said("The company's first car was red & small.", hidden) == []


def test_other_letters_are_read_in_the_way_the_page_says():
    page = '<meta charset="iso-8859-1"><p>Café</p>'.encode("latin1")
    assert says(text_of(page, "text/html"), "Café")


@pytest.mark.skipif(not shutil.which("pdftotext"), reason="pdftotext is not installed")
def test_a_damaged_pdf_is_just_an_empty_page():
    assert text_of(b"%PDF-1.4 nonsense", "application/pdf").strip() == ""


@pytest.mark.parametrize("page", ["%PDF-1.4", "\n\n%PDF-1.4"])
def test_a_pdf_that_cannot_be_read_here_is_reported(page, monkeypatch):
    monkeypatch.setattr(quotes.shutil, "which", lambda name: None)
    assert said("Anything", page) == ["source 1: the page does not open (a PDF needs the program pdftotext)"]


def test_a_pdf_that_takes_too_long_is_reported(monkeypatch):
    def slow(command, **_):
        raise quotes.subprocess.TimeoutExpired(command, 90)

    monkeypatch.setattr(quotes.shutil, "which", lambda name: name)
    monkeypatch.setattr(quotes.subprocess, "run", slow)
    assert said("Anything", "%PDF-1.4") == ["source 1: the page does not open (the PDF takes too long)"]


# --- opening pages ---


def test_a_page_that_does_not_open_is_reported_and_not_guessed():
    assert said("Anything", page=403) == ["source 1: the page does not open (HTTP 403)"]
    assert said("Anything", page=requests.ConnectTimeout("…")) == ["source 1: the page does not open (ConnectTimeout)"]


def test_a_connection_that_breaks_costs_one_page_and_not_the_others():
    web = Web(page=Broken(), **{"https://paper.example/news/2": ARTICLE})
    sources = [{"url": PAGE, "quote": "Anything"}, {"url": "https://paper.example/news/2", "quote": "The first cars"}]
    problems = check([{"id": 1, "name": "Works", "sources": sources}], web, sleep=web.slept.append)
    assert problems == {"1 Works": ["source 1: the page does not open (ChunkedEncodingError)"]}


def test_a_page_without_an_end_is_left(monkeypatch):
    monkeypatch.setattr(quotes, "MOST", 1000)
    assert said("The first cars", ARTICLE + "<p>More.</p>" * 200) == ["source 1: the page does not open (it is too large)"]


def test_a_site_whose_rules_do_not_open_is_not_said_to_forbid_programs():
    web = Web(page=ARTICLE, **{"https://paper.example/robots.txt": requests.ConnectTimeout("…")})
    sources = [{"url": PAGE, "quote": "Anything"}, {"url": "https://paper.example/news/2", "quote": "Anything"}]
    problems = check([{"id": 1, "name": "Works", "sources": sources}], web, sleep=web.slept.append)
    assert problems == {"1 Works": [f"source {n}: the page does not open (ConnectTimeout)" for n in (1, 2)]}


def test_a_site_that_does_not_want_programs_is_left_alone():
    web = {"https://paper.example/robots.txt": "User-agent: *\nDisallow: /news/"}
    assert said("The first cars", ARTICLE, **web) == ["source 1: the page does not open (robots.txt does not allow it)"]


def test_every_page_is_opened_once_and_no_site_is_hurried():
    other = "https://ministry.example/1"
    web = Web(page=ARTICLE, **{other: "<p>It opened in 2019.</p>"})
    sources = [
        {"url": PAGE, "quote": "It cost"},
        {"url": PAGE, "quote": "The first cars"},
        {"url": other, "quote": "It opened in 2019."},
        {"url": "https://paper.example/news/2", "quote": "Gone"},
    ]
    problems = check([{"id": 1, "name": "Works", "sources": sources}], web, sleep=web.slept.append)
    assert problems == {"1 Works": ["source 4: the page does not open (HTTP 404)"]}
    assert web.asked.count(PAGE) == 1
    assert web.asked.count("https://paper.example/robots.txt") == 1
    assert len([pause for pause in web.slept if pause > 0]) == 3  # after each robots.txt, and between the two pages
