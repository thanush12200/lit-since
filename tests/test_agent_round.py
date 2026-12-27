"""Everybody answers the same places, and every answer is written down at once."""

import json
from contextlib import nullcontext

import pytest

pytest.importorskip("mcp", reason="needs the extra 'agent'")

from test_agent_ask import AROUND, STEEL, Model, Wiki

from agent import round as rounds
from agent.round import _how, agent_answers, answers, main, places, program_answers, report, version
from agent.server import make

FACTS = {"lat": 20.0, "lon": 80.0, "since": 2019, "slowly": False, "came": 2019, "accepted": [["hill", "steel"]]}
PLACES = [{"id": 1, "part": "tuning"} | FACTS, {"id": 2, "part": "locked"} | FACTS, {"id": 3, "part": "tuning"} | FACTS]


def tools(atlas):
    return make(atlas, Wiki(), lambda lat, lon: None)


@pytest.fixture
def file(tmp_path):
    (tmp_path / "places.json").write_text(json.dumps({"places": PLACES}))
    return tmp_path / "places.json"


def test_nobody_learns_from_the_places_that_count(file):
    assert [one["id"] for one in places("tuning", file)] == [1, 3]
    assert [one["id"] for one in places("locked", file)] == [2]


def test_six_places_of_our_own_are_there_to_try_a_model_with(tmp_path):
    ours = places("practice")
    assert [one["id"] for one in ours] == [1, 2, 3, 4, 5, 6]
    assert all(one["about"] for one in ours)


@pytest.mark.parametrize("names", [[], [[]], [["Hill", "Steel"]], [["nh44"]], [["hill steel"]], ["hill"]])
def test_a_place_without_a_name_that_an_answer_can_have_stops_everything(tmp_path, names):
    (tmp_path / "places.json").write_text(json.dumps({"places": [PLACES[0] | {"accepted": names}]}))
    with pytest.raises(ValueError, match="1"):
        places("tuning", tmp_path / "places.json")


def test_both_programs_answer_every_place(file, tmp_path, atlas):
    for _ in range(2):  # the second time replaces the first one
        program_answers(places("tuning", file), atlas(**AROUND), tmp_path / "out", "v1")
    assert len((tmp_path / "out" / "nearest.jsonl").read_text().splitlines()) == 2
    said = answers(tmp_path / "out" / "nearest.jsonl")
    assert list(said) == [1, 3]
    assert said[1] is None  # its map is another one than the one of this test
    assert answers(tmp_path / "out" / "careful.jsonl")[3]["name"] == "Hill Steel"


def test_nobody_gets_the_accepted_names(file, tmp_path, atlas, monkeypatch):
    got = []

    async def ask(place, model, tools):
        got.append(place)
        return {"id": place["id"], "answer": None}

    monkeypatch.setattr(rounds, "ask", ask)
    monkeypatch.setattr(rounds, "PROGRAMS", {"a program": lambda atlas, place: got.append(place)})
    program_answers(places("tuning", file), atlas(), tmp_path, "v1")
    agent_answers(places("tuning", file), tools(atlas()), Model(), tmp_path / "agent-1.jsonl", "v1")
    assert [place["id"] for place in got] == [1, 3, 1, 3]
    assert all(set(place) == {"id", "lat", "lon", "since", "slowly", "came"} for place in got)


def test_the_agent_goes_on_where_it_was_stopped(file, tmp_path, atlas):
    out, here = tmp_path / "out" / "agent-1.jsonl", tools(atlas(**AROUND))
    with pytest.RaisesGroup(IndexError, flatten_subgroups=True):  # this model has nothing to say about the second place
        agent_answers(places("tuning", file), here, Model(("finish", STEEL)), out, "v1")
    assert list(answers(out)) == [1]
    agent_answers(places("tuning", file), here, Model(("give_up", {"because": "?"})), out, "v1")
    assert {number: one and one["name"] for number, one in answers(out).items()} == {1: "Hill Steel", 3: None}
    said = [json.loads(line) for line in out.read_text().splitlines()]
    assert [(one["model"], one["version"]) for one in said] == [("a model", "v1")] * 2


def test_new_answers_are_never_mixed_with_the_ones_of_another_version_or_model(file, tmp_path, atlas):
    out, here = tmp_path / "agent-1.jsonl", tools(atlas(**AROUND))
    for name, made in (("a model", "v0"), ("another model", "v1")):
        old = json.dumps({"id": 1, "answer": None, "model": name, "version": made}) + "\n"
        out.write_text(old)
        with pytest.raises(ValueError, match="another model or version"):
            agent_answers(places("tuning", file), here, Model(("finish", STEEL)), out, "v1")
        assert out.read_text() == old


@pytest.mark.parametrize("changed", ["atlas.db", "ask.py", "models.json"])
def test_a_version_is_all_that_decides_an_answer(tmp_path, changed):
    for name in ("atlas.db", "ask.py", "models.json"):
        (tmp_path / name).write_text("one")
    before = version(tmp_path / "atlas.db", tmp_path)
    assert before == version(tmp_path / "atlas.db", tmp_path)
    (tmp_path / changed).write_text("two")
    assert version(tmp_path / "atlas.db", tmp_path) != before


def test_only_the_first_round_always_takes_the_most_likely_word():
    assert _how("bolt-e4b", 1) == {"temperature": 0, "seed": 1}
    assert _how("bolt-e4b", 3) == {"temperature": 1.0, "top_p": 0.95, "top_k": 64, "min_p": 0, "seed": 3}


def test_the_rounds_can_run_on_three_machines(file, tmp_path, atlas, monkeypatch):
    ran = []
    monkeypatch.setenv("LIT_WORK", str(tmp_path))
    monkeypatch.setattr(rounds, "closed", lambda lat, lon: None)
    monkeypatch.setattr(rounds, "version", lambda file: "v1")
    monkeypatch.setattr(rounds, "Atlas", lambda file: atlas(**AROUND))
    monkeypatch.setattr(rounds, "served", lambda name, folder: nullcontext("http://model"))
    monkeypatch.setattr(rounds, "agent_answers", lambda *all: ran.append((all[3].name, all[2].how["seed"])))
    monkeypatch.setattr("opentelemetry.trace.set_tracer_provider", lambda provider: None)
    asked = ["tuning", "--places", str(file), "--results", str(tmp_path), "--model", "bolt-e4b"]
    main([*asked, "--round", "2"])
    assert ran == [("agent-2.jsonl", 2)]
    main(asked)
    assert ran[1:] == [("agent-1.jsonl", 1), ("agent-2.jsonl", 2), ("agent-3.jsonl", 3)]


def test_nothing_is_said_about_a_closed_place_that_somebody_brings(file, tmp_path, atlas, monkeypatch):
    monkeypatch.setenv("LIT_WORK", str(tmp_path))
    monkeypatch.setattr(rounds, "closed", lambda lat, lon: "military land")
    monkeypatch.setattr(rounds, "Atlas", lambda file: atlas(**AROUND))
    with pytest.raises(ValueError, match="nothing is said about the places \\[1, 3\\]"):
        main(["tuning", "--places", str(file), "--results", str(tmp_path)])


def write(folder, name, names, **by):
    """What one of them said about the places 1, 2 and 3."""
    by = {"model": name.split("-")[0], "version": "v1"} | by
    lines = [{"id": number, "answer": one and {"name": one}} | by for number, one in enumerate(names, 1)]
    (folder / f"{name}.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines))


@pytest.fixture
def said(tmp_path, monkeypatch):
    """What everybody said about all three places."""
    monkeypatch.setattr(rounds, "ROUNDS", 1)
    write(tmp_path, "nearest", [None] * 3)
    write(tmp_path, "careful", ["Dale"] * 3)
    write(tmp_path, "agent-1", ["Hill Steel"] * 3)
    return tmp_path


def test_the_report_compares_everybody_and_says_who_wins(file, said):
    text = report("locked", said, file)
    assert "| nearest | 0 | 0 | 1 |" in text
    assert "| careful | 0 | 1 | 0 |" in text
    assert "| agent, round 1 | 1 | 0 | 0 |" in text
    assert "The agent is agent v1." in text
    assert text.endswith("The agent does not go live.")


def test_the_round_in_the_middle_counts_and_not_the_first_one(file, said, monkeypatch):
    monkeypatch.setattr(rounds, "ROUNDS", 3)
    write(said, "agent-1", [None] * 3)
    write(said, "agent-2", ["Hill Steel"] * 3)
    write(said, "agent-3", ["Hill Steel", None, None])
    text = report("tuning", said, file)
    assert "The middle round counts: 1 of 2 right" in text
    assert "- Against nearest: only the agent knows 1, only nearest knows 0" in text


def test_there_is_no_result_before_everybody_has_answered_everything(file, said, monkeypatch):
    monkeypatch.setattr(rounds, "ROUNDS", 2)
    write(said, "agent-1", ["Hill Steel"])
    text = report("tuning", said, file)
    assert "| agent, round 1 | 1 | 0 | 0 |" in text
    assert "| agent, round 2 | 0 | 0 | 0 |" in text
    assert text.endswith("There is no result yet. Answers are missing: agent, round 1 (1 of 2), agent, round 2 (2 of 2).")


@pytest.mark.parametrize("by", [{"version": "v2"}, {"model": "another"}])
def test_rounds_of_different_versions_or_models_have_no_result(file, said, monkeypatch, by):
    monkeypatch.setattr(rounds, "ROUNDS", 2)
    write(said, "agent-2", ["Hill Steel"] * 3, **by)
    text = report("locked", said, file)
    assert text.endswith("There is no result: the answers are of different models or versions.")


def test_only_the_places_that_count_decide(file, said):
    text = report("tuning", said, file)
    assert "| agent, round 1 | 2 | 0 | 0 |" in text
    assert "live" not in text
    assert text.endswith("Not good enough to go on: fewer than 12 of 20 right.")
