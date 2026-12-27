"""Lets everybody answer the same places. Each answer is written down at once, so a stopped round goes on later.
Every line says which model and which version gave it, and lines of different ones are never mixed.

python -m agent.round practice                      the two programs without a model
python -m agent.round practice --model bolt-e4b-thinks    the agent, three rounds, with a model on this machine
python -m agent.round practice --model ... --round 2    only one of the rounds, so that three machines can share them
python -m agent.round practice --report             who was right how often
python -m agent.round tuning ...                    the same with the places to learn from
python -m agent.round locked ...                    the same with the places that count
"""

import argparse
import asyncio
import json
import time
from collections.abc import Callable
from hashlib import sha256
from pathlib import Path

from mcp import Client
from mcp.server import MCPServer
from opentelemetry import trace

from pipeline import osm, proof
from pipeline.osm import closed
from pipeline.paths import work

from .ask import Model, ask
from .atlas import Atlas
from .checks import words
from .model import Local
from .score import against, count, live, middle, stop, wilson
from .serve import MODELS, served
from .server import make
from .simple import careful, nearest
from .traces import kept_in
from .wikipedia import Wikipedia

PLACES = Path(__file__).with_name("places.json")
PRACTICE = Path(__file__).with_name("practice.json")  # six places of our own, to try a model with
RESULTS = Path(__file__).with_name("results")
PROGRAMS = {"nearest": nearest, "careful": careful}
GIVEN = ("id", "lat", "lon", "since", "slowly", "came")  # nobody gets more than this about a place
ROUNDS = 3


def places(part: str, file: Path | None = None) -> list[dict]:
    """The places for "practice", the ones to learn from ("tuning") or the ones that count ("locked")."""
    file = file or (PRACTICE if part == "practice" else PLACES)
    found = [one for one in json.loads(file.read_text())["places"] if one["part"] == part]
    if missing := [one["id"] for one in found if not _can_be_right(one["accepted"])]:
        raise ValueError(f"nobody wrote down the right names of {missing} so that an answer can have them")
    return found


def _can_be_right(names: list[list[str]]) -> bool:
    """Is there a name, and is each of them a list of words like the ones that an answer is cut into?"""
    return bool(names) and all(name and isinstance(name, list) and words(" ".join(name)) == name for name in names)


def version(atlas: Path, code: Path = Path(__file__).parent) -> str:
    """The first letters of a checksum over all that decides an answer: this code, the models, the rules, the atlas."""
    found = sha256()
    for file in (*sorted(code.glob("*.py")), code / "models.json", Path(osm.__file__), Path(proof.__file__), atlas):
        found.update(file.read_bytes())
    return found.hexdigest()[:12]


def _lines(file: Path) -> list[dict]:
    return [json.loads(line) for line in file.read_text().splitlines()] if file.exists() else []


def answers(file: Path) -> dict[int, dict | None]:
    return {one["id"]: one["answer"] for one in _lines(file)}


def program_answers(asked: list[dict], atlas: Atlas, folder: Path, made: str) -> None:
    for name, program in PROGRAMS.items():
        (folder / f"{name}.jsonl").unlink(missing_ok=True)  # it costs nothing to ask again
        for place in asked:
            said = {"id": place["id"], "answer": program(atlas, _given(place)), "model": name, "version": made}
            _write(folder / f"{name}.jsonl", said)


def agent_answers(asked: list[dict], server: MCPServer, model: Model, out: Path, made: str) -> None:
    """Asks for the places that have no line yet."""
    by = {"model": model.name, "version": made}
    if any(one | by != one for one in _lines(out)):
        raise ValueError(f"{out} has answers of another model or version. Move it away first")
    done = answers(out)

    async def talk() -> None:
        async with Client(server) as tools:
            for place in asked:
                if place["id"] not in done:
                    begun = time.monotonic()
                    said = await ask(_given(place), model, tools)
                    _write(out, said | {"seconds": round(time.monotonic() - begun, 1)} | by)

    asyncio.run(talk())


def report(part: str, folder: Path, file: Path | None = None) -> str:
    """A table, and what follows from it, in Markdown. Nothing follows before everybody has answered every place."""
    asked = places(part, file)
    rounds = {f"agent, round {number}": folder / f"agent-{number}.jsonl" for number in range(1, ROUNDS + 1)}
    said = {name: _lines(where) for name, where in ({one: folder / f"{one}.jsonl" for one in PROGRAMS} | rounds).items()}
    rows, missing = {}, []
    for name, given in said.items():
        there = {one["id"]: one["answer"] for one in given}
        rows[name] = count([place for place in asked if place["id"] in there], there)
        if late := sum(place["id"] not in there for place in asked):
            missing.append(f"{name} ({late} of {len(asked)})")
    lines = ["| | right | wrong name | no answer |", "|---|---|---|---|"]
    lines += [f"| {name} | {one['right']} | {one['wrong']} | {one['silent']} |" for name, one in rows.items()]
    models = {one["model"] for name in rounds for one in said[name]}
    versions = {one["version"] for given in said.values() for one in given}
    if missing:
        return "\n".join([*lines, "", f"There is no result yet. Answers are missing: {', '.join(missing)}."])
    if len(models) > 1 or len(versions) > 1:
        return "\n".join([*lines, "", "There is no result: the answers are of different models or versions."])
    programs, agent = {name: rows[name] for name in PROGRAMS}, [rows[name] for name in rounds]
    best = middle(agent)
    low, high = wilson(best["right"], len(asked))
    lines += ["", f"The agent is {models.pop()} {versions.pop()}."]
    lines += [f"The middle round counts: {best['right']} of {len(asked)} right, which can mean {low:.0%} to {high:.0%}."]
    for name, program in programs.items():
        one = against(best, program)
        lines.append(
            f"- Against {name}: only the agent knows {one['only_agent']}, only {name} knows {one['only_program']}, "
            f"p = {one['p']:.2f}. {'Beaten' if one['beats'] else 'Not beaten'}."
        )
    if part == "locked":
        lines += ["", f"The agent {'goes' if live(agent, programs) else 'does not go'} live."]
    if part == "tuning" and (why := stop(agent)):
        lines += ["", f"Not good enough to go on: {why}."]
    return "\n".join(lines)


def _given(place: dict) -> dict:
    return {key: place[key] for key in GIVEN}


def _write(file: Path, said: dict) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    with file.open("a") as out:
        out.write(json.dumps(said, ensure_ascii=False) + "\n")


def _door(ours: bool) -> Callable[[float, float], str | None]:
    """Why nothing may be said about a place. The list of closed land is not public, so GitHub's machines lack it.

    That does for our own places, which were compared with the list before they became public. What the tools
    find around them is still checked word by word. Whoever brings other places needs the list.
    """
    there = (work() / "osm" / "closed.json").exists()
    return closed if there or not ours else lambda lat, lon: None


def _how(name: str, number: int) -> dict:
    """The first round always takes the most likely word, the others what the maker of the model advises."""
    return ({"temperature": 0} if number == 1 else MODELS["models"][name]["how"]) | {"seed": number}


def main(words: list[str] | None = None) -> None:
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("part", choices=("practice", "tuning", "locked"))
    options.add_argument("--model", choices=MODELS["models"])
    options.add_argument("--round", type=int, choices=range(1, ROUNDS + 1), help="only this one")
    options.add_argument("--report", action="store_true")
    options.add_argument("--places", type=Path, help="other places than ours")
    options.add_argument("--results", type=Path, default=RESULTS, help="the folder for the answers")
    said = options.parse_args(words)
    folder = said.results / said.part
    if said.report:
        print(report(said.part, folder, said.places))
        return
    asked, shut, file = places(said.part, said.places), _door(ours=not said.places), work() / "atlas.db"
    if secret := [one["id"] for one in asked if shut(one["lat"], one["lon"])]:
        raise ValueError(f"nothing is said about the places {secret}")
    atlas, made = Atlas(file), version(file)
    if not said.model:
        program_answers(asked, atlas, folder, made)
        return
    trace.set_tracer_provider(kept_in(work() / "traces.jsonl"))
    server = make(atlas, Wikipedia(work() / "wikipedia"), shut)
    with served(said.model, work() / "models") as address:
        for number in [said.round] if said.round else range(1, ROUNDS + 1):
            model = Local(address, said.model, _how(said.model, number))
            agent_answers(asked, server, model, folder / f"agent-{number}.jsonl", made)


if __name__ == "__main__":
    main()
