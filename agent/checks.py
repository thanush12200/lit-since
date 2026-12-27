"""Is an answer proven by what the tools said? Nobody has to believe a model: what fails here is thrown away."""

import re
from collections.abc import Iterator

from pipeline.osm import sensitive_name
from pipeline.proof import APART, KINDS, out_of_time

from .tools import Record, only_neighbour

NAMED = tuple(kind for kind in KINDS if kind not in ("town", "village"))  # the lights are far from these


def words(text: str) -> list[str]:
    """Without capital letters and signs. "NH44" is the same as "NH 44"."""
    return re.findall(r"[^\W\d]+|\d+", text.casefold())


def problems(answer: dict, seen: list[Record], light: dict) -> list[str]:
    """Why this answer does not count. It has a name, a kind and the number of the record that proves it."""
    number = answer["record"]
    if not isinstance(number, int) or not 1 <= number <= len(seen):
        return ["no tool gave this record"]
    return [*_name(answer, seen[number - 1]), *_place(seen[number - 1]), *_time(seen[number - 1], light)]


def _name(answer: dict, record: Record) -> Iterator[str]:
    """The name has to stand in one piece among the thing's own names. Words from here and there make up a new one."""
    said = words(answer["name"])
    if not said or f" {' '.join(said)} " not in f" {' '.join(words(record['says']))} ":
        yield "the record does not say this name"
    elif set(said) <= set(words(record["places"])):
        yield "it is only the name of a place"
    if answer["kind"] not in NAMED:
        yield "there is no such kind"
    if sensitive_name({"name": answer["name"]}):
        yield "it must not be named"


def _place(record: Record) -> Iterator[str]:
    if only_neighbour(record):
        yield "it is a village or a town"
    if record["km"] is None:
        yield "nobody says where it is"
    elif record["km"] > APART:
        yield "it is too far away"


def dated(light: dict) -> bool:
    """Do the pictures say when the light came, or when most of it did?"""
    return bool(_years(light))


def _years(light: dict) -> list[int]:
    return [year for year in (light["since"], light["came"]) if isinstance(year, int)]


def _time(record: Record, light: dict) -> Iterator[str]:
    """Works bring their light when they open, or up to three years earlier. Not knowing the year is no mistake."""
    if not dated(light) or not record["since"]:
        return
    if record["kind"] != "application":
        if record["status"] != "construction":
            yield from out_of_time({"opened": str(record["since"])}, light)
    elif record["status"] == "new" and (last := max(_years(light))) < record["since"]:  # nobody builds before asking
        yield f"the light came in {last}, before they asked in {record['since']}"
