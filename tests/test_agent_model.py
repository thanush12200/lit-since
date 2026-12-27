"""How a model server is asked. The server here only repeats what the test gives it."""

import json

import pytest
import requests

pytest.importorskip("mcp", reason="needs the extra 'agent'")

from agent.ask import Stuck
from agent.model import Local

CALL = {"id": "1", "type": "function", "function": {"name": "give_up", "arguments": "{}"}}


class Session:
    def __init__(self, *replies):
        self.replies, self.asked = list(replies), []

    def post(self, address, json, timeout):
        self.asked.append((address, json))
        status, said = self.replies.pop(0)
        if isinstance(said, Exception):
            raise said
        reply = requests.Response()
        reply.status_code, reply._content = status, as_bytes(said)
        return reply


def as_bytes(said):
    return json.dumps(said).encode()


def says(**message):
    usage = {"prompt_tokens": 90, "completion_tokens": 7}
    return 200, {"choices": [{"message": {"role": "assistant", "content": None} | message}], "usage": usage}


def test_a_model_has_to_choose_one_tool_and_its_tokens_are_counted():
    session = Session(says(tool_calls=[CALL], timings="fast"))
    said, used = Local("http://here:8080", "bolt", {"temperature": 0, "seed": 1}, session)([{"role": "user"}], ["a tool"])
    assert said == {"role": "assistant", "content": None, "tool_calls": [CALL]}
    assert used == {"read": 90, "written": 7}
    address, asked = session.asked[0]
    assert address == "http://here:8080/v1/chat/completions"
    assert (asked["tool_choice"], asked["parallel_tool_calls"], asked["tools"]) == ("required", False, ["a tool"])
    assert (asked["temperature"], asked["seed"], asked["model"]) == (0, 1, "bolt")


def test_what_a_model_thought_goes_back_to_it_with_the_next_question():
    said, _ = Local("http://here", "bolt", {}, Session(says(tool_calls=[CALL], reasoning_content="A road is dark.")))([], [])
    assert said["reasoning_content"] == "A road is dark."


def test_a_conversation_that_is_too_long_has_its_own_name():
    full = {"error": {"code": 400, "type": "exceed_context_size_error", "message": "the request exceeds ..."}}
    with pytest.raises(Stuck, match="its memory is full"):
        Local("http://here", "bolt", {}, Session((400, full)))([], [])


def test_one_accident_is_forgiven_but_not_two():
    here = Session((0, requests.ConnectionError()), says(content="yes"))
    assert Local("http://here", "bolt", {}, here, pause=0)([], [])[0]["content"] == "yes"
    gone = (0, requests.ConnectionError())
    with pytest.raises(requests.ConnectionError):  # the round ends: without a server every answer would be missing
        Local("http://here", "bolt", {}, Session(gone, gone), pause=0)([], [])


def test_when_the_server_cannot_read_what_the_model_wrote_only_this_place_is_lost():
    broken = (500, {"error": {"code": 500, "message": "Failed to parse input at pos 12"}})
    with pytest.raises(Stuck, match="Failed to parse input at pos 12"):
        Local("http://here", "bolt", {}, Session(broken, broken), pause=0)([], [])
    assert Local("http://here", "bolt", {}, Session(broken, says(content="yes")), pause=0)([], [])[0]["content"] == "yes"
