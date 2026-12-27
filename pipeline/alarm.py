"""An alarm clock for the morning job, made of waiting rooms.

    python -m pipeline.alarm look       what to do now: ring, and wait in which room
    python -m pipeline.alarm waited     did the room keep the clock as long as it should? If not, the exit code is 1
    python -m pipeline.alarm rooms      builds the rooms. Once, by somebody who may change the settings

GitHub's own timer starts jobs hours late or not at all (docs/morning.md). But GitHub can also hold back
a job for a fixed number of minutes. That is exact, uses no machine and costs nothing. Each room here
is such an "environment" with a "wait timer". The clock waits in the largest room that fits, starts
itself again, and so gets nearer to the time at which it has to ring. It needs only the standard library.
"""

import json
import os
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta

INDIA = timedelta(hours=5, minutes=30)
# In India. NASA has the pictures of the night at about 05:20. The second one is for days on which it is late
RINGS = (time(5, 20), time(9, 13))
ROOMS = (480, 240, 120, 60, 30, 15, 5)  # minutes
JUST_NOW = timedelta(minutes=20)  # a clock that starts so shortly after a ring does not know whether there was one


@dataclass(frozen=True)
class Step:
    rings: bool
    last: bool  # of the day
    ring: datetime  # the next one
    room: int  # minutes


def next_ring(moment: datetime) -> datetime:
    days = (moment.date(), moment.date() + timedelta(1))
    return min(ring for day in days for clock in RINGS if (ring := datetime.combine(day, clock)) > moment)


def look(now: datetime, ring: datetime | None = None, rooms: Sequence[int] = ROOMS) -> Step:
    """`ring` is the time that this clock has been waiting for. A new clock does not have one."""
    ring = ring or next_ring(now - JUST_NOW)
    rings, last = ring <= now, ring.time() == RINGS[-1]
    if rings:
        ring = next_ring(now)
    left = (ring - now) / timedelta(minutes=1)
    return Step(rings, rings and last, ring, next((room for room in rooms if room <= left), rooms[-1]))


def oldest(mine: int, runs: list[dict], before: int | None = None) -> bool:
    """Only one clock may run. `before` is the one that has just started this one and is about to end."""
    return not any(run["databaseId"] < mine and run["databaseId"] != before for run in runs if run["status"] != "completed")


def waited(room: int, since: datetime, now: datetime) -> bool:
    """A room without a wait timer lets everybody through, and the clock would start itself every few seconds."""
    return now - since >= timedelta(minutes=room - 1)


def gh(*arguments: str) -> str:
    return subprocess.run(["gh", *arguments], check=True, stdout=subprocess.PIPE, text=True).stdout


def greenwich() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None, microsecond=0)


def rooms_here() -> list[int]:
    """Those that really hold a job back. In a private repository there are none, unless a company pays for it."""
    timers = {
        place["name"]: rule["wait_timer"]
        for place in json.loads(gh("api", "repos/{owner}/{repo}/environments?per_page=100"))["environments"]
        for rule in place["protection_rules"]
        if "wait_timer" in rule
    }
    return [room for room in ROOMS if timers.get(f"wait-{room}") == room]


def tell(text: str) -> None:
    print(text, file=sys.stderr)  # the other output is for GitHub


def main(arguments: list[str]) -> int:
    now = greenwich() + INDIA
    given = {name: os.environ.get(name, "") for name in ("RING", "BEFORE", "ROOM", "SINCE")}
    match arguments:
        case ["look"]:
            runs = json.loads(gh("run", "list", "--workflow", "alarm.yml", "--limit", "50", "--json", "databaseId,status"))
            if not oldest(int(os.environ["GITHUB_RUN_ID"]), runs, int(given["BEFORE"] or 0)):
                tell("Another clock is running already.")
            elif not (rooms := rooms_here()):
                tell("There are no waiting rooms here. In a public repository, python -m pipeline.alarm rooms builds them.")
            else:
                step = look(now, datetime.fromisoformat(given["RING"]) if given["RING"] else None, rooms)
                tell(f"{'Rings now, and next' if step.rings else 'Rings'} at {step.ring}. Waits {step.room} minutes.")
                print(f"rings={step.rings}".lower(), f"last={step.last}".lower(), sep="\n")
                print(f"ring={step.ring.isoformat()}", f"room={step.room}", f"since={now.isoformat()}", sep="\n")
        case ["waited"]:
            if not waited(int(given["ROOM"]), datetime.fromisoformat(given["SINCE"]), now):
                tell(f"The room of {given['ROOM']} minutes let the clock through too early, so it stops here.")
                return 1
        case ["rooms"]:
            for room in ROOMS:
                place = f"repos/{{owner}}/{{repo}}/environments/wait-{room}"
                gh("api", "--silent", "--method", "PUT", place, "--field", f"wait_timer={room}")
                tell(f"wait-{room}")
        case _:
            tell(__doc__)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
