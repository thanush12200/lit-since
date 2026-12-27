"""Downloading and running a model server. The one here is a few lines of Python."""

import hashlib
import io
import stat
import sys
import tarfile

import pytest
import requests

pytest.importorskip("mcp", reason="needs the extra 'agent'")

from agent import serve
from agent.serve import MODELS, get, served

SERVER = f"""#!{sys.executable}
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
class Health(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b"ok")
    def log_message(self, *_): pass
print(sys.argv[1:], flush=True)
if "bad" in open(sys.argv[sys.argv.index("-m") + 1]).read(): sys.exit(3)
HTTPServer(("127.0.0.1", int(sys.argv[sys.argv.index("--port") + 1])), Health).serve_forever()
"""


def packed(program, folder="llama-b1"):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as archive:
        entry = tarfile.TarInfo(f"{folder}/llama-server")
        entry.size, entry.mode = len(program), stat.S_IRWXU
        archive.addfile(entry, io.BytesIO(program.encode()))
    return out.getvalue()


@pytest.fixture
def files(monkeypatch):
    """What the internet has: one server and two models."""
    there = {"https://x/server": packed(SERVER), "https://x/server-b2": packed(SERVER, "llama-b2")}
    there |= {"https://x/good": b"good model", "https://x/bad": b"bad model"}
    asked = []

    class Reply:
        def __init__(self, data):
            self.data = data

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def raise_for_status(self):
            pass

        def iter_content(self, size):
            yield from (self.data[at : at + 4] for at in range(0, len(self.data), 4))

    def find(address, stream, timeout):
        asked.append(address)
        return Reply(there[address])

    def entry(name):
        return {"url": f"https://x/{name}", "sha256": hashlib.sha256(there[f"https://x/{name}"]).hexdigest()}

    monkeypatch.setattr(requests, "get", find)
    models = {name: entry(name) | {"server": ["--extra"], "how": {"temperature": 1}} for name in ("good", "bad")}
    models["good-thinks"] = models["good"] | {"server": ["--thoughts"]}
    ours = {"program": entry("server"), "newer": entry("server-b2"), "server": ["-c", "9"], "models": models}
    monkeypatch.setattr(serve, "MODELS", ours)
    return asked


def test_a_file_is_downloaded_once_and_only_kept_when_it_is_the_right_one(files, tmp_path):
    right = hashlib.sha256(b"good model").hexdigest()
    assert get("https://x/good", right, tmp_path / "a" / "model").read_bytes() == b"good model"
    get("https://x/good", right, tmp_path / "a" / "model")
    assert files == ["https://x/good"]
    with pytest.raises(ValueError, match="not the file"):
        get("https://x/bad", right, tmp_path / "other")
    assert not (tmp_path / "other").exists()


def test_a_model_answers_until_nobody_needs_it_any_more(files, tmp_path):
    with served("good", tmp_path) as address:
        assert requests.Session().get(f"{address}/health", timeout=5).text == "ok"
    with pytest.raises(requests.ConnectionError):
        requests.Session().get(f"{address}/health", timeout=5)
    log = (tmp_path / "server.log").read_text()
    assert "'--host', '127.0.0.1'" in log
    assert "'-c', '9'" in log
    assert "'--extra'" in log


def test_two_of_them_do_not_get_into_each_others_way(files, tmp_path):
    with served("good", tmp_path) as one, served("good", tmp_path) as two:
        assert one != two


def test_a_newer_program_takes_the_place_of_an_older_one(files, tmp_path, monkeypatch):
    assert serve._program(tmp_path).parent.name == "llama-b1"
    monkeypatch.setitem(serve.MODELS, "program", serve.MODELS["newer"])
    assert serve._program(tmp_path).parent.name == "llama-b2"


def test_one_file_can_be_used_in_two_ways(files, tmp_path):
    for name in ("good", "good-thinks"):
        with served(name, tmp_path):
            pass
    assert files.count("https://x/good") == 1
    assert "'--thoughts'" in (tmp_path / "server.log").read_text()


def test_a_server_that_does_not_start_is_not_waited_for(files, tmp_path):
    with pytest.raises(RuntimeError, match="ended with 3"), served("bad", tmp_path):
        pass


def test_every_model_has_what_it_needs():
    assert set(MODELS["models"]) >= {"bolt-e2b", "bolt-e4b"}
    for entry in (MODELS["program"], *MODELS["models"].values()):
        assert entry["url"].startswith("https://")
        assert len(entry["sha256"]) == 64
    for name, model in MODELS["models"].items():
        assert ("on" in model["server"][model["server"].index("--reasoning") :][:2]) == name.endswith("-thinks")
