"""Every step of the agent can be read again later."""

import json

import pytest

pytest.importorskip("mcp", reason="needs the extra 'agent'")

from agent.traces import kept_in


def test_each_span_is_one_line_at_the_end_of_the_file(tmp_path):
    file = tmp_path / "new" / "traces.jsonl"
    for name in ("first run", "second run"):
        tracer = kept_in(file).get_tracer("test")
        with tracer.start_as_current_span(name), tracer.start_as_current_span("a step", attributes={"said": "no\nyes"}):
            pass
    steps = [json.loads(line) for line in file.read_text().splitlines()]
    assert [one["name"] for one in steps] == ["a step", "first run", "a step", "second run"]
    assert steps[0]["attributes"]["said"] == "no\nyes"
    assert steps[0]["parent_id"] == steps[1]["context"]["span_id"]
