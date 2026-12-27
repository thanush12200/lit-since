"""Who was right how often. The rules were written before anybody was asked."""

from math import comb, sqrt

from .checks import words

STATES = ("right", "wrong", "silent")
MORE = 6  # so many more of the 40 places the agent has to get right than each program
ENOUGH, MISTAKES = 12, 3  # of the 20 places to learn from: fewer right or more wrong names end the project


def state(place: dict, answer: dict | None) -> str:
    """An answer is right when it has all words of one of the accepted names."""
    if answer is None:
        return "silent"
    said = set(words(answer["name"]))
    return "right" if any(said.issuperset(name) for name in place["accepted"]) else "wrong"


def count(places: list[dict], answers: dict[int, dict | None]) -> dict:
    """What came of each place, and how often. Every place needs a line in the answers."""
    by = {place["id"]: state(place, answers[place["id"]]) for place in places}
    return {name: sum(one == name for one in by.values()) for name in STATES} | {"by": by}


def middle(rounds: list[dict]) -> dict:
    """The round in the middle, neither the best nor the worst one."""
    return sorted(rounds, key=lambda one: (one["right"], -one["wrong"]))[len(rounds) // 2]


def against(agent: dict, program: dict) -> dict:
    """The agent beats a program with six more right answers, unless it also names more wrong things.

    `p` is the chance of such a difference between two that are equally good (McNemar's exact test).
    """
    only_agent = sum(one == "right" != program["by"][number] for number, one in agent["by"].items())
    only_program = sum(one == "right" != agent["by"][number] for number, one in program["by"].items())
    beats = agent["right"] - program["right"] >= MORE and agent["wrong"] <= program["wrong"]
    differ = only_agent + only_program
    chance = 2 * sum(comb(differ, number) for number in range(min(only_agent, only_program) + 1)) / 2**differ
    return {"beats": beats, "only_agent": only_agent, "only_program": only_program, "p": min(chance, 1.0)}


def live(agent: list[dict], programs: dict[str, dict]) -> bool:
    """Does the agent go to work? Only when its middle round beats every program."""
    return all(against(middle(agent), program)["beats"] for program in programs.values())


def stop(agent: list[dict]) -> str | None:
    """Why the agent is not worth another try with the places to learn from."""
    best = middle(agent)
    if best["wrong"] > MISTAKES:
        return f"more than {MISTAKES} wrong names"
    if best["right"] < ENOUGH:
        return f"fewer than {ENOUGH} of 20 right"
    return None


def wilson(right: int, total: int) -> tuple[float, float]:
    """The range in which the true share lies with 95% certainty."""
    z = 1.96
    share, room = right / total, 1 + z * z / total
    centre = (share + z * z / (2 * total)) / room
    half = z * sqrt(share * (1 - share) / total + z * z / (4 * total * total)) / room
    return max(centre - half, 0.0), min(centre + half, 1.0)
