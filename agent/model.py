"""A small open model behind llama.cpp's server. Any server that speaks this chat format would do."""

import time

import requests

from .ask import Stuck

LONGEST = 1500  # tokens of one answer. A call of a tool needs about 60, thoughts have a limit in models.json
PATIENCE = 900  # seconds for one answer
KEPT = ("role", "content", "tool_calls", "reasoning_content")


class Local:
    """`how` is what the maker advises: temperature and the like."""

    def __init__(self, address: str, name: str, how: dict, session=requests, pause: float = 10):
        self.address, self.name, self.how, self.session, self.pause = address, name, how, session, pause

    def __call__(self, messages: list[dict], tools: list[dict]) -> tuple[dict, dict]:
        asked = {"model": self.name, "messages": messages, "tools": tools, "max_tokens": LONGEST}
        asked |= {"tool_choice": "required", "parallel_tool_calls": False} | self.how
        try:
            answer = self._post(asked)
        except requests.RequestException:
            time.sleep(self.pause)
            answer = self._again(asked)
        message, usage = answer["choices"][0]["message"], answer["usage"]
        said = {key: message[key] for key in KEPT if key in message}
        return said, {"read": usage["prompt_tokens"], "written": usage["completion_tokens"]}

    def _again(self, asked: dict) -> dict:
        """A server that is gone ends the round. One that cannot read what the model wrote only ends this place."""
        try:
            return self._post(asked)
        except requests.HTTPError as error:
            raise Stuck(f"the server says {error.response.status_code}: {error.response.text[:200]}") from None

    def _post(self, asked: dict) -> dict:
        reply = self.session.post(f"{self.address}/v1/chat/completions", json=asked, timeout=PATIENCE)
        if reply.status_code == 400 and "exceed_context_size_error" in reply.text:
            raise Stuck("its memory is full")
        reply.raise_for_status()
        return reply.json()
