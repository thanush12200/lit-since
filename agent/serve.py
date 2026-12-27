"""Runs a small open model on this machine, with llama.cpp, for as long as something asks it.

Both are downloaded once, and only kept when their checksum is right. Which ones there are: agent/models.json.
"""

import json
import os
import socket
import subprocess
import tarfile
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from hashlib import sha256
from pathlib import Path

import requests

MODELS = json.loads(Path(__file__).with_name("models.json").read_text())
PATIENCE = 300  # seconds until a server has read its model


def get(address: str, checksum: str, file: Path) -> Path:
    if not file.exists():
        file.parent.mkdir(parents=True, exist_ok=True)
        part, found = file.with_name(f"{file.name}.part"), sha256()
        with requests.get(address, stream=True, timeout=60) as reply, part.open("wb") as out:
            reply.raise_for_status()
            for piece in reply.iter_content(1 << 20):
                found.update(piece)
                out.write(piece)
        if found.hexdigest() != checksum:
            raise ValueError(f"{address} is not the file that was tried here")
        part.replace(file)
    return file


@contextmanager
def served(name: str, folder: Path) -> Iterator[str]:
    """The address of a server with this model. It is stopped at the end."""
    model, port = MODELS["models"][name], _free_port()
    address = f"http://127.0.0.1:{port}"
    file = get(model["url"], model["sha256"], folder / model["url"].rsplit("/", 1)[-1])
    options = [
        "-m",
        file,
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "-t",
        str(os.cpu_count()),
        *MODELS["server"],
        *model["server"],
    ]
    with (folder / "server.log").open("w") as log:
        server = subprocess.Popen([_program(folder), *options], stdout=log, stderr=subprocess.STDOUT)
    try:
        _wait(server, address)
        yield address
    finally:
        server.terminate()
        server.wait(30)


def _free_port() -> int:
    """One that nothing else uses, not even a server of an earlier round."""
    with socket.socket() as one:
        one.bind(("127.0.0.1", 0))
        return one.getsockname()[1]


def _program(folder: Path) -> Path:
    address, checksum = MODELS["program"]["url"], MODELS["program"]["sha256"]
    archive = get(address, checksum, folder / address.rsplit("/", 1)[-1])
    unpacked = folder / f"server-{checksum[:8]}"
    with tarfile.open(archive) as packed:
        packed.extractall(unpacked, filter="data")
    return next(unpacked.glob("*/llama-server"))


def _wait(server: subprocess.Popen, address: str) -> None:
    for _ in range(PATIENCE):
        if server.poll() is not None:
            raise RuntimeError(f"the server ended with {server.returncode}, see server.log")
        with suppress(requests.RequestException):
            if requests.Session().get(f"{address}/health", timeout=5).ok:
                return
        time.sleep(1)
    raise RuntimeError("the server was not ready in time, see server.log")
