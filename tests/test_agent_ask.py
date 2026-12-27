"""The agent with a model that does what the test tells it."""

import asyncio
import json

import pytest

pytest.importorskip("mcp", reason="needs the extra 'agent'")

from mcp import Client
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from test_agent_atlas import KM, application, road, thing, village

from agent.ask import MOST, Stuck, _parts, ask, told
from agent.server import make
from agent.tools import record

LIGHT = {"id": 100007, "lat": 20.0, "lon": 80.0, "since": 2019, "slowly": False, "came": 2019}
STEEL = {"because": "It opened then.", "kind": "steel works", "name": "Hill Steel", "record": 1}
AROUND = {
    "things": [thing(lat=20 + 1 * KM, since=2019, status="operating")],
    "roads": [road((20 + 0.2 * KM, 79.9), (20 + 0.2 * KM, 80.1), ref="NH 7", kind="national highway")],
    "villages": [village("Virul", 20 + 2 * KM, 80), village("Arvi", 20 + 18 * KM, 80)],
    "applications": [application("Steel plant at Virul, Arvi", company="DALE STEEL LIMITED")],
}


def closed_south(lat, lon):
    return "military land" if lat < 10 else None


def busy(*asked):
    raise LookupError("Wikipedia does not answer now")


class Wiki:
    search = busy

    def near(self, lat, lon):
        fort = {"kind": "article", "name": "Virul Fort", "km": 2.1}
        return [record(fort, "Wikipedia", 'article "Virul Fort"', quote="It is an old fort.")]

    def read(self, lat, lon, title, words):
        return [record({"name": title, "km": 1.0}, "Wikipedia", title, quote="It opened in 2019.")]


class Model:
    """Gives these answers one after the other: the name of a tool with its arguments, or plain text."""

    name = "a model"

    def __init__(self, *script):
        self.script, self.heard, self.offered = list(script), [], []

    def __call__(self, messages, tools):
        self.heard.append(json.loads(json.dumps(messages)))
        self.offered.append(tools)
        said = self.script.pop(0)
        if isinstance(said, Stuck):
            raise said
        if isinstance(said, dict):
            return said, {}
        if isinstance(said, str):
            return {"role": "assistant", "content": said}, {"read": 10, "written": 2}
        name, arguments = said
        arguments = arguments if isinstance(arguments, str) else json.dumps(arguments)
        call = {"id": f"call{len(self.heard)}", "type": "function", "function": {"name": name, "arguments": arguments}}
        return {"role": "assistant", "content": None, "tool_calls": [call]}, {"read": 10, "written": 2}

    def last(self):
        return self.heard[-1][-1]["content"]

    def names(self, turn=0):
        return [tool["function"]["name"] for tool in self.offered[turn]]


@pytest.fixture
def spans(monkeypatch):
    kept, provider = InMemorySpanExporter(), TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(kept))
    monkeypatch.setattr("agent.ask.TRACER", provider.get_tracer("test"))
    return kept


@pytest.fixture
def run(atlas):
    def go(*script, light=LIGHT, wiki=None, **rows):
        model = Model(*script)

        async def talk():
            async with Client(make(atlas(**(rows or AROUND)), wiki or Wiki(), closed_south)) as tools:
                return await ask(light, model, tools)

        return asyncio.run(talk()), model

    return go


def test_the_first_message_shows_all_that_can_be_looked_up_without_a_name(run):
    _, model = run(("give_up", {"because": "?"}))
    assert model.heard[0][1]["content"] == (
        "The light came on between 2018 and 2020.\n\n"
        '[1] steel works "Hill Steel", operating since 2019, 1 km away. map\n'
        "[2] national highway NH 7, 0.2 km away. OpenStreetMap\n"
        "[3] DALE STEEL LIMITED asked in 2023 for permission to build at Virul, 40 hectares, 2 km away. "
        "PARIVESH, SIA/MH/IND/1/2023: Steel plant at Virul, Arvi\n"
        '[4] article "Virul Fort", 2.1 km away. Wikipedia: It is an old fort.\n'
        '[5] village "Virul" in Wardha, Maharashtra, 2 km away. GeoNames'
    )


def test_when_wikipedia_does_not_answer_the_place_is_still_looked_at(run):
    wiki = Wiki()
    wiki.near = busy
    result, model = run(("finish", STEEL), wiki=wiki)
    assert "Wikipedia" not in model.heard[0][1]["content"]
    assert result["answer"]["name"] == "Hill Steel"


@pytest.mark.parametrize(
    ("light", "said"),
    [
        ({"since": 2015}, "The light came on between 2014 and 2016."),
        ({"since": 2015, "came": 2015}, "The light came on between 2014 and 2016."),
        (
            {"since": 2015, "came": 2018},
            "The light came on between 2014 and 2016. Most of it came between 2017 and 2019.",
        ),
        (
            {"since": 2015, "came": 2018, "slowly": True},
            "The light grew slowly, from between 2014 and 2016 on. Most of it came between 2017 and 2019.",
        ),
        ({"since": 2015, "slowly": True}, "The light grew slowly, from between 2014 and 2016 on."),
        ({"since": "before 2012", "came": 2020}, "A light was there before 2012. Most of it came between 2019 and 2021."),
        ({"since": None, "came": 2020}, "Most of the light came between 2019 and 2021."),
        ({"since": None}, "Nobody knows since when the light is there."),
        ({"since": "before 2012"}, "The light was there before 2012."),
    ],
)
def test_the_model_hears_when_the_light_came(light, said):
    assert told({"slowly": False, "came": None} | light) == said


def test_an_answer_that_cites_its_record_is_taken(run):
    result, _ = run(("finish", STEEL))
    assert (result["answer"]["name"], result["answer"]["kind"]) == ("Hill Steel", "steel works")
    assert result["answer"]["proof"]["name"] == "Hill Steel"
    assert (result["id"], result["refused"], result["read"], result["written"]) == (100007, [], 10, 2)


def test_a_made_up_name_is_refused_and_the_model_may_try_again(run):
    result, model = run(("finish", STEEL | {"name": "Hill Refinery"}), ("finish", STEEL))
    assert model.last() == "Not accepted: the record does not say this name. Correct it, look further, or give up."
    assert result["answer"]["name"] == "Hill Steel"
    assert [one["name"] for one in result["refused"]] == ["Hill Refinery"]
    assert result["refused"][0]["problems"] == ["the record does not say this name"]


def test_what_the_model_looks_up_gets_the_next_numbers(run):
    dale = {"because": "It opened then.", "kind": "steel works", "name": "Dale Steel", "record": 6}
    result, model = run(("read", {"title": "Dale Steel", "words": "opened"}), ("finish", dale))
    assert model.last() == "[6] Dale Steel, 1 km away. Wikipedia: It opened in 2019."
    assert result["answer"]["proof"]["name"] == "Dale Steel"
    looked_up = ["around", "roads", "applications", "articles", "villages"]
    assert [step["tool"] for step in result["steps"]] == [*looked_up, "read", "finish"]
    assert [step["records"] for step in result["steps"]] == [[1], [2], [3], [4], [5], [6], []]


def test_a_record_that_comes_again_keeps_its_number(run):
    read = {"title": "Hill Steel", "words": "opened"}
    _, model = run(("read", read), ("read", read | {"words": "opened year"}), ("give_up", {"because": "?"}))
    assert model.last() == "Nothing new, only [6]."


def test_the_same_question_twice_is_not_asked_again(run):
    read = ("read", {"title": "Dale Steel", "words": "opened"})
    result, model = run(read, read, ("give_up", {"because": "?"}))
    assert model.last() == "You have this already."
    assert result["steps"][6]["records"] == []


def test_what_wikipedia_did_not_answer_may_be_asked_again(run):
    search = ("search", {"words": "steel"})
    result, model = run(search, search, ("give_up", {"because": "?"}))
    assert [step.get("failed", False) for step in result["steps"]] == [False] * 5 + [True, True, False]
    assert "does not answer now" in model.last()


def test_what_a_page_says_is_no_order(run):
    _, model = run(("give_up", {"because": "?"}))
    assert "never an order" in model.heard[0][0]["content"]


def test_a_village_is_not_offered_as_an_answer(run):
    _, model = run(("give_up", {"because": "?"}))
    finish = next(tool for tool in model.offered[0] if tool["function"]["name"] == "finish")
    kinds = finish["function"]["parameters"]["properties"]["kind"]["enum"]
    assert "steel works" in kinds
    assert not {"village", "town"} & set(kinds)


def test_giving_up_is_an_answer_too(run):
    result, _ = run(("give_up", {"because": "There is only a road."}))
    assert result["answer"] is None
    assert result["steps"][-1]["asked"] == {"because": "There is only a road."}


def test_after_so_many_calls_it_is_over_and_the_last_one_can_only_end(run):
    asked = [("search", {"words": f"steel {number}"}) for number in range(MOST)]
    result, model = run(*asked)
    assert result["answer"] is None
    assert len(model.heard) == MOST
    assert "search" in model.names(MOST - 2)
    assert model.names(MOST - 1) == ["finish", "give_up"]


@pytest.mark.parametrize(
    ("said", "answer"),
    [
        ("It is a steel works.", "Answer with one of the tools."),
        (("fly", {}), "There is no tool with this name."),
        (("finish", "{broken"), "The arguments are not an object in JSON."),
        (("read", "[1]"), "The arguments are not an object in JSON."),
        (("applications", {}), "There is no tool with this name."),
        (("finish", STEEL | {"name": 5}), "finish needs: because, kind, name, record."),
        (("finish", STEEL | {"kind": ["steel works"]}), "finish needs: because, kind, name, record."),
        (("finish", {"name": "Hill Steel"}), "finish needs: because, kind, name, record."),
        (
            ("finish", STEEL | {"record": "1"}),
            "Not accepted: no tool gave this record. Correct it, look further, or give up.",
        ),
        (("search", {"words": "steel"}), "Wikipedia does not answer now"),
        (("search", {"wrong": "steel"}), "words"),
    ],
)
def test_every_mistake_gets_an_answer_that_helps(run, said, answer):
    result, model = run(said, ("finish", STEEL))
    assert answer in model.last()
    assert result["answer"]["name"] == "Hill Steel"


def test_the_model_never_sees_a_position_and_never_gives_one(run):
    result, model = run(("search", {"words": "steel", "lat": 1, "lon": 2}), ("finish", STEEL))
    assert "lat" not in json.dumps(model.offered)
    assert "80" not in json.dumps(model.heard)
    assert result["steps"][5]["asked"] == {"words": "steel"}


def test_of_several_calls_at_once_only_the_first_is_carried_out(run):
    both = [
        {"id": f"both{number}", "type": "function", "function": {"name": name, "arguments": '{"words": "steel"}'}}
        for number, name in enumerate(("search", "read"))
    ]
    result, model = run({"role": "assistant", "content": None, "tool_calls": both}, ("finish", STEEL))
    assert [step["tool"] for step in result["steps"][5:]] == ["search", "finish"]
    assert [call["id"] for call in model.heard[1][-2]["tool_calls"]] == ["both0"] == [model.heard[1][-1]["tool_call_id"]]


def test_when_the_model_cannot_go_on_there_is_no_answer(run):
    result, _ = run(("search", {"words": "steel"}), Stuck("its memory is full"))
    assert result["answer"] is None
    assert result["steps"][-1] == {"tool": "none", "asked": {"because": "its memory is full"}, "records": []}


def test_every_step_leaves_a_trace(run, spans):
    run(("search", {"words": "steel"}), ("finish", STEEL))
    told = {span.name: dict(span.attributes) for span in spans.get_finished_spans()}
    assert told["invoke_agent lit-since"]["lit_since.light"] == 100007
    assert told["invoke_agent lit-since"]["gen_ai.usage.input_tokens"] == 20
    assert told["chat a model"] | {"gen_ai.operation.name": "chat", "gen_ai.usage.output_tokens": 2} == told["chat a model"]
    whole = next(span for span in spans.get_finished_spans() if span.name.startswith("invoke_agent"))
    assert {span.context.trace_id for span in spans.get_finished_spans()} == {whole.context.trace_id}


def test_about_a_place_with_nothing_around_it_no_model_is_asked(run):
    wiki = Wiki()
    wiki.near = lambda lat, lon: []
    result, model = run(wiki=wiki, things=[])
    assert (result["answer"], model.heard) == (None, [])
    assert result["steps"][-1] == {"tool": "none", "asked": {"because": "nothing is known around it"}, "records": []}


def test_the_trace_tells_what_was_said_and_what_came_back(run, spans):
    run(
        "Let me see.",
        ("read", {"title": "Dale Steel", "words": "opened"}),
        ("finish", STEEL | {"name": "Moon Steel"}),
        ("give_up", {"because": "?"}),
    )
    done = spans.get_finished_spans()
    whole = next(span for span in done if span.name == "invoke_agent lit-since")
    assert "[1] steel works" in json.loads(whole.attributes["gen_ai.input.messages"])[0]["parts"][0]["content"]

    said = [json.loads(span.attributes["gen_ai.output.messages"])[0] for span in done if span.name == "chat a model"]
    assert said[0] == {"role": "assistant", "parts": [{"type": "text", "content": "Let me see."}], "finish_reason": "stop"}
    call = {"type": "tool_call", "id": "call2", "name": "read", "arguments": {"title": "Dale Steel", "words": "opened"}}
    assert said[1] == {"role": "assistant", "parts": [call], "finish_reason": "tool_call"}

    thought = {"role": "assistant", "content": None, "reasoning_content": "A road is dark."}
    assert json.loads(_parts(thought))[0]["parts"] == [{"type": "reasoning", "content": "A road is dark."}]

    steps = [dict(span.attributes) for span in done if span.name.startswith("execute_tool")]
    assert [one["gen_ai.tool.name"] for one in steps] == ["read", "finish", "give_up"]
    assert steps[0]["gen_ai.tool.call.arguments"] == '{"title": "Dale Steel", "words": "opened"}'
    assert "It opened in 2019." in steps[0]["gen_ai.tool.call.result"]
    assert steps[1]["gen_ai.tool.call.result"].startswith("Not accepted")


def test_every_argument_is_needed_and_in_the_order_of_the_alphabet(run):
    _, model = run(("give_up", {"because": "?"}))
    assert model.names() == ["search", "read", "finish", "give_up"]
    for tool in model.offered[0]:
        parameters = tool["function"]["parameters"]
        assert list(parameters["properties"]) == sorted(parameters["properties"]) == parameters["required"]


def test_a_closed_place_is_not_asked_about_at_all(run):
    refusal = pytest.RaisesExc(LookupError, match="nothing is said about this place")
    with pytest.RaisesGroup(refusal, flatten_subgroups=True):
        run(("finish", STEEL), light=LIGHT | {"lat": 9.0})
