"""The photograph of last night, published every morning.

    python -m pipeline.morning [--until 07:15]

Runs pipeline.lastnight and puts every new photograph on the branch last-night at once, from where
deploy.yml takes it to the website. The branch holds only these files and has no history. A night that is
there already is not made again, so this may be started as often as one likes. If a photograph is still
missing at the end, the exit code is 3.
"""

import argparse
import json
import subprocess
import sys
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from time import sleep

from pipeline import lastnight
from pipeline.nights import INDIA_TIME
from pipeline.paths import site

BRANCH = "last-night"
FIRST = time(5, 10)  # NASA has the pictures at about 05:20. Long before that there is no point in waiting
WAIT = timedelta(minutes=4)  # between two looks
KEPT = 60  # mornings in the notes


def india_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None) + INDIA_TIME


def git(*arguments: str, given: bytes | None = None) -> bytes:
    return subprocess.run(["git", *arguments], input=given, check=True, stdout=subprocess.PIPE).stdout


def fetch(folder: Path) -> None:
    """Gets what is published now. On the first morning there is nothing."""
    if not git("ls-remote", "origin", f"refs/heads/{BRANCH}"):
        return
    git("fetch", "--quiet", "--depth", "1", "origin", BRANCH)
    folder.mkdir(parents=True, exist_ok=True)
    for name in git("ls-tree", "--name-only", "FETCH_HEAD").decode().split():
        (folder / name).write_bytes(git("show", f"FETCH_HEAD:{name}"))


def publish(folder: Path, title: str) -> None:
    """One commit without a parent: the pictures of all mornings would make the repository very large."""
    entries = ""
    for path in sorted(folder.iterdir()):
        entries += f"100644 blob {git('hash-object', '-w', str(path)).decode().strip()}\t{path.name}\n"
    tree = git("mktree", given=entries.encode()).decode().strip()
    commit = git("commit-tree", tree, "-m", title).decode().strip()
    git("push", "--quiet", "--force", "origin", f"{commit}:refs/heads/{BRANCH}")


def renew_website() -> None:
    """The photograph is on its branch already, so a website that cannot be asked now is no reason to stop."""
    command = ["gh", "workflow", "run", "deploy.yml", "-f", "photograph=true"]
    asked = subprocess.run(command, capture_output=True, text=True)
    if asked.returncode:
        print(f"the website does not have the new photograph: {asked.stderr.strip()}")


def photographs(folder: Path, night: date) -> list[str]:
    """Those of this night that are in the folder."""
    facts = folder / "last-night.json"
    known = json.loads(facts.read_text()) if facts.exists() else {}
    return known["files"] if known.get("night") == str(night) else []


def note(folder: Path, now: datetime, files: list[str]) -> None:
    """Remembers when each photograph came. The website tells how often it was there before seven."""
    path = folder / "mornings.json"
    mornings = json.loads(path.read_text()) if path.exists() else {}
    times = mornings.setdefault(str(now.date()), {})
    for name in files:
        times.setdefault(name, f"{now:%H:%M}")
    path.write_text(json.dumps(dict(sorted(mornings.items())[-KEPT:]), indent=1))


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pipeline.morning", description=__doc__.split("\n")[0])
    parser.add_argument("--until", type=time.fromisoformat, help="look again every four minutes until this time in India")
    until = parser.parse_args(arguments).until

    folder, night = site() / "wallpaper", india_now().date() - timedelta(1)
    wanted = {f"{frame.name}.jpg" for frame in lastnight.FRAMES}
    fetch(folder)
    published = photographs(folder, night)
    while not wanted <= set(published):
        lastnight.main([])
        files = photographs(folder, night)
        if new := [name for name in files if name not in published]:
            note(folder, india_now(), new)
            publish(folder, f"The night of {night}")
            renew_website()
            published = files
        if wanted <= set(published):
            break
        now = india_now()
        if until is None or now.time() < FIRST or now + WAIT > datetime.combine(now.date(), until):
            return lastnight.OLD_PICTURE
        sleep(WAIT.seconds)
    print(f"night of {night}: all photographs are on the branch {BRANCH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
