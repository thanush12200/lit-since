"""The tools as other programs see them, over MCP but without a network."""

import asyncio

import pytest

pytest.importorskip("mcp", reason="needs the extra 'agent'")

from mcp import Client
from test_agent_atlas import KM, thing, village

from agent import server
from agent.server import make
from agent.tools import record
from pipeline import osm


def closed_south(lat, lon):
    return "military land" if lat < 10 else None


def article(name, spot=(20.0, 80.0), quote="It opened in 2019."):
    return record({"kind": "article", "name": name, "spot": spot}, "Wikipedia", name, quote=quote)


class Wiki:
    def near(self, lat, lon):
        return [
            article("Hill Steel"),
            article("Hill Air Force Station"),
            article("Hill Fort", spot=(9.9, 80.0)),
            article("Hill Lake", quote="The army trains here."),
            article("Steel", spot=None),
        ]

    def search(self, lat, lon, words):
        raise LookupError("Wikipedia does not answer now")

    def read(self, lat, lon, title, words):
        return [article(title)]


@pytest.fixture
def ask(atlas):
    def run(what, *arguments, **rows):
        async def talk():
            async with Client(make(atlas(**rows), Wiki(), closed_south), raise_exceptions=True) as client:
                return await getattr(client, what)(*arguments)

        return asyncio.run(talk())

    return run


HERE = {"lat": 20.0, "lon": 80.0}


def test_every_tool_only_reads_and_says_what_it_does(ask):
    tools = ask("list_tools").tools
    assert [tool.name for tool in tools] == ["around", "roads", "villages", "applications", "articles", "search", "read"]
    assert all(tool.annotations.read_only_hint and len(tool.description) > 40 for tool in tools)


def test_a_model_reads_lines_and_a_program_gets_the_facts(ask):
    result = ask("call_tool", "around", HERE, things=[thing(lat=20 + 1 * KM), thing(name="Dale Steel", lat=20 + 2 * KM)])
    assert [block.text for block in result.content] == [
        'steel works "Hill Steel", 1 km away. map',
        'steel works "Dale Steel", 2 km away. map',
    ]
    assert [one["km"] for one in result.structured_content["result"]] == [1.0, 2.0]


def test_nothing_found_is_said_in_words(ask):
    result = ask("call_tool", "around", HERE)
    assert result.content[0].text == "Nothing is known here."
    assert result.structured_content == {"result": []}


def test_an_article_is_read_for_certain_words(ask):
    result = ask("call_tool", "read", HERE | {"title": "Hill Steel", "words": "opened"})
    assert result.content[0].text == "Hill Steel. Wikipedia: It opened in 2019."


@pytest.mark.parametrize("tool", ["around", "roads", "villages", "applications", "articles", "search", "read"])
def test_no_tool_says_anything_about_closed_land(ask, tool):
    more = {"search": {"words": "steel"}, "read": {"title": "Hill Steel", "words": "opened"}}.get(tool, {})
    result = ask("call_tool", tool, {"lat": 9.0, "lon": 80.0} | more, things=[thing(lat=9.0)])
    assert result.is_error
    assert result.content[0].text.endswith("nothing is said about this place")


def test_what_is_found_near_an_open_place_can_be_closed_too(ask):
    lines = [block.text for block in ask("call_tool", "articles", HERE).content]
    assert lines == ["Hill Steel. Wikipedia: It opened in 2019.", "Steel. Wikipedia: It opened in 2019."]
    result = ask("call_tool", "read", HERE | {"title": "Hill Ordnance Factory", "words": "opened"})
    assert result.content[0].text == "Nothing is known here."


def test_the_real_server_knows_the_real_list_of_closed_land():
    assert server.make.__defaults__ == (osm.closed,)


def test_a_refusal_is_a_sentence_that_the_model_can_read(ask):
    result = ask("call_tool", "search", HERE | {"words": "steel"}, villages=[village("Virul", 20.0, 80.0)])
    assert result.is_error
    assert "Wikipedia does not answer now" in result.content[0].text


def test_a_place_outside_india_is_refused_before_anything_is_looked_up(ask):
    result = ask("call_tool", "around", {"lat": 51.5, "lon": 0.0})
    assert result.is_error
    assert "68" in result.content[0].text
