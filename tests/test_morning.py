import json
import os
import subprocess
from datetime import datetime

import pytest

from pipeline import morning
from pipeline.lastnight import OLD_PICTURE


def git(*arguments, folder):
    return subprocess.run(["git", "-C", str(folder), *arguments], check=True, capture_output=True, text=True).stdout


class Night:
    """Stands for pipeline.lastnight: at every look, the next set of photographs is there."""

    def __init__(self, folder, clock, looks):
        self.folder, self.clock, self.looks = folder, clock, list(looks)

    def __call__(self, arguments):
        there = self.looks.pop(0)
        self.clock.minutes += 1
        self.folder.mkdir(parents=True, exist_ok=True)
        for name in there:
            (self.folder / name).write_bytes(f"{name} of 2026-12-26 at {self.clock.minutes}".encode())
        if there:
            (self.folder / "last-night.json").write_text(json.dumps({"night": "2026-12-26", "files": there}))
        return 0 if "mac.jpg" in there and "phone.jpg" in there else OLD_PICTURE


class Clock:
    """Half past six in India on 27 December, and it only moves when somebody waits."""

    minutes = 0

    def now(self):
        return datetime(2026, 12, 27, 6, 30 + self.minutes)

    def sleep(self, seconds):
        self.minutes += seconds // 60


BOTH = ["phone.jpg", "small.jpg", "mac.jpg"]


@pytest.fixture
def start(monkeypatch, tmp_path):
    """Starts the program in a fresh copy of the repository, as GitHub does. The remote one stays."""
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    for name in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{name}_NAME", "test")
        monkeypatch.setenv(f"GIT_{name}_EMAIL", "test@example.org")
    # Stands for GitHub's command: it notes what it was asked, and which photographs were there by then.
    gh, asked = tmp_path / "tools" / "gh", tmp_path / "asked"
    gh.parent.mkdir()
    gh.write_text(f"""#!/bin/sh
echo "$* | $(git -C '{remote}' ls-tree --name-only last-night | grep jpg | xargs)" >>'{asked}'
[ -z "$GH_FAILS" ] || {{ echo "HTTP 502" >&2; exit 1; }}
""")
    gh.chmod(0o755)
    monkeypatch.setenv("PATH", f"{gh.parent}:{os.environ['PATH']}")
    clock, copies = Clock(), []

    def run(*looks, arguments=()):
        copy = tmp_path / f"copy-{len(copies)}"
        copies.append(copy)
        subprocess.run(["git", "clone", "-q", str(remote), str(copy)], check=True, capture_output=True)
        monkeypatch.chdir(copy)
        monkeypatch.setenv("LIT_SITE", str(copy / "site"))
        night = Night(copy / "site" / "wallpaper", clock, looks)
        monkeypatch.setattr(morning.lastnight, "main", night)
        monkeypatch.setattr(morning, "india_now", clock.now)
        monkeypatch.setattr(morning, "sleep", clock.sleep)
        code = morning.main(list(arguments))
        assert not night.looks, "it should have looked again"
        return code

    run.remote, run.clock = remote, clock
    run.asked = lambda: asked.read_text().splitlines() if asked.exists() else []
    return run


def published(start, name):
    return git("show", f"last-night:{name}", folder=start.remote)


def names(start):
    return git("ls-tree", "--name-only", "last-night", folder=start.remote).split()


def test_the_photographs_are_published_on_their_own_branch(start):
    assert start(BOTH) == 0
    assert names(start) == ["last-night.json", "mac.jpg", "mornings.json", "phone.jpg", "small.jpg"]
    assert published(start, "phone.jpg") == "phone.jpg of 2026-12-26 at 1"


def test_the_website_gets_every_photograph_as_soon_as_it_is_there(start):
    start(["phone.jpg", "small.jpg"], BOTH, arguments=["--until", "07:00"])
    assert start.asked() == [
        "workflow run deploy.yml -f photograph=true | phone.jpg small.jpg",
        "workflow run deploy.yml -f photograph=true | mac.jpg phone.jpg small.jpg",
    ]
    start()
    assert len(start.asked()) == 2, "nothing was new"


def test_the_photographs_stay_when_the_website_cannot_be_asked(start, monkeypatch, capfd):
    monkeypatch.setenv("GH_FAILS", "1")
    assert start(BOTH) == 0
    assert "phone.jpg" in names(start)
    assert "HTTP 502" in capfd.readouterr().out


def test_the_branch_has_no_history(start):
    start(BOTH)
    start.clock.now = lambda: datetime(2026, 12, 28, 6, 30)
    start([*BOTH])
    assert git("rev-list", "--count", "last-night", folder=start.remote).strip() == "1"


def test_a_night_that_is_there_already_is_not_made_again(start):
    start(BOTH)
    assert start() == 0


def test_the_phone_does_not_wait_for_the_computer(start):
    assert start(["phone.jpg", "small.jpg"]) == OLD_PICTURE
    assert "phone.jpg" in names(start)
    assert start(BOTH) == 0
    assert published(start, "mac.jpg") == "mac.jpg of 2026-12-26 at 2"


def test_without_a_new_photograph_the_old_ones_stay(start):
    start(BOTH)
    before = git("rev-parse", "last-night", folder=start.remote)
    start.clock.now = lambda: datetime(2026, 12, 28, 6, 30)
    assert start([]) == OLD_PICTURE
    assert git("rev-parse", "last-night", folder=start.remote) == before


def test_it_looks_again_until_the_given_time(start):
    assert start([], ["phone.jpg", "small.jpg"], BOTH, arguments=["--until", "07:00"]) == 0
    assert start.clock.now() == datetime(2026, 12, 27, 6, 41)  # three looks, and two waits of four minutes


def test_it_gives_up_at_the_given_time(start):
    assert start([], [], arguments=["--until", "06:39"]) == OLD_PICTURE


def test_in_the_middle_of_the_night_it_looks_only_once(start):
    start.clock.now = lambda: datetime(2026, 12, 27, 3, 0)
    assert start([], arguments=["--until", "07:15"]) == OLD_PICTURE


def test_every_photograph_is_published_as_soon_as_it_is_there(start, monkeypatch):
    seen = []
    monkeypatch.setattr(start.clock, "sleep", lambda seconds: seen.append(names(start)), raising=False)
    start(["phone.jpg", "small.jpg"], BOTH, arguments=["--until", "07:00"])
    assert "phone.jpg" in seen[0]
    assert "mac.jpg" not in seen[0]


def test_the_time_of_every_photograph_is_noted_once(start):
    start(["phone.jpg", "small.jpg"])
    start(BOTH)
    assert json.loads(published(start, "mornings.json")) == {
        "2026-12-27": {"phone.jpg": "06:31", "small.jpg": "06:31", "mac.jpg": "06:32"}
    }


def test_the_notes_of_the_last_sixty_mornings_are_kept(tmp_path):
    for day in range(1, 32):
        for month in (1, 3, 5):
            morning.note(tmp_path, datetime(2026, month, day, 6, 30), ["phone.jpg"])
    noted = json.loads((tmp_path / "mornings.json").read_text())
    assert len(noted) == 60
    assert list(noted) == sorted(noted)
    assert list(noted)[-1] == "2026-05-31"
