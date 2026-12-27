import heapq
import json
import random
from datetime import datetime, timedelta

import pytest

from pipeline import alarm
from pipeline.alarm import look, next_ring, oldest, waited


def at(day, clock):
    return datetime.fromisoformat(f"2026-12-{day} {clock}")


def test_it_rings_early_for_the_photograph_and_once_more_later():
    assert next_ring(at(27, "00:10")) == at(27, "05:20")
    assert next_ring(at(27, "05:20")) == at(27, "09:13")
    assert next_ring(at(27, "09:13")) == at(28, "05:20")
    assert next_ring(datetime(2026, 12, 31, 20, 0)) == datetime(2027, 1, 1, 5, 20)


@pytest.mark.parametrize(
    ("now", "room"),
    [("20:00", 480), ("21:19", 480), ("21:21", 240), ("03:00", 120), ("04:45", 30), ("05:14", 5), ("05:19", 5)],
)
def test_it_waits_in_the_largest_room_that_fits(now, room):
    day = 27 if now > "12" else 28
    step = look(at(day, now), ring=at(28, "05:20"))
    assert (step.rings, step.ring, step.room) == (False, at(28, "05:20"), room)


def test_it_rings_when_the_time_has_come_and_waits_for_the_next_one():
    step = look(at(28, "05:21"), ring=at(28, "05:20"))
    assert (step.rings, step.ring, step.room) == (True, at(28, "09:13"), 120)


def test_a_clock_that_was_held_up_rings_late_rather_than_never():
    step = look(at(28, "11:00"), ring=at(28, "05:20"))
    assert (step.rings, step.ring) == (True, at(29, "05:20"))


def test_a_new_clock_rings_when_the_time_has_just_passed():
    assert look(at(28, "05:30")).rings
    assert not look(at(28, "05:50")).rings
    assert not look(at(28, "05:15")).rings


def test_only_the_second_ring_of_a_day_is_the_last_one():
    assert not look(at(28, "05:21"), ring=at(28, "05:20")).last
    assert look(at(28, "09:14"), ring=at(28, "09:13")).last


def runs(**status):
    return [{"databaseId": int(name[1:]), "status": state} for name, state in status.items()]


def test_the_oldest_clock_goes_on_and_the_others_stop():
    assert oldest(7, runs(_9="queued", _7="in_progress", _3="completed"))
    assert not oldest(9, runs(_9="in_progress", _7="waiting"))


def test_the_clock_that_started_this_one_does_not_count():
    assert oldest(9, runs(_9="in_progress", _7="in_progress"), before=7)
    assert not oldest(9, runs(_9="in_progress", _7="in_progress", _5="waiting"), before=7)


def test_a_room_without_a_door_stops_the_clock():
    """Without a wait timer the job starts at once. The clock would then start itself again every few seconds."""
    assert not waited(480, at(27, "20:00"), at(27, "20:01"))
    assert not waited(5, at(27, "20:00"), at(27, "20:03"))
    assert waited(480, at(27, "20:00"), at(28, "04:00"))
    assert waited(5, at(27, "20:00"), at(27, "20:05"))


class GitHub:
    """Runs clocks as GitHub does: late starts, runs that die, and a timer that keeps no time."""

    def __init__(self, seed, days, lost=0.0):
        self.dice, self.lost = random.Random(seed), lost
        self.begin = datetime(2026, 12, 27, 12, 0)
        self.end = self.begin + timedelta(days)
        self.events, self.status, self.rings, self.number = [], {}, [], 0
        planned = self.begin
        while planned < self.end:  # the timer: planned every three hours, up to 17 hours late, one in three never comes
            if self.dice.random() < 2 / 3:
                self.at(planned + timedelta(minutes=self.dice.uniform(0, 17 * 60)), self.create)
            planned += timedelta(hours=3)

    def at(self, when, what, *given):
        self.number += 1
        heapq.heappush(self.events, (when, self.number, what, given))

    def soon(self, now, most=90):
        return now + timedelta(seconds=self.dice.uniform(5, most))

    def create(self, now, ring=None, before=None):
        run = len(self.status) + 1
        self.status[run] = "queued"
        self.at(self.soon(now), self.look, run, ring, before)

    def look(self, now, run, ring, before):
        self.status[run] = "in_progress"
        there = [{"databaseId": number, "status": state} for number, state in self.status.items()]
        if not oldest(run, there, before):
            return self.at(self.soon(now, 15), self.finish, run)
        step = look(now, ring)
        if step.rings:
            self.rings.append(now)
            self.at(now + timedelta(minutes=self.dice.uniform(2, 115)), self.create)  # the morning job winds up the clock
        assert "waiting" not in self.status.values(), "there are two clocks"
        self.status[run] = "waiting"
        self.at(self.soon(now + timedelta(minutes=step.room)), self.leave, run, now, step)

    def leave(self, now, run, since, step):
        assert waited(step.room, since, now)
        if self.dice.random() >= self.lost:
            self.create(now, step.ring, before=run)
        self.status[run] = "in_progress"
        self.at(self.soon(now, 15), self.finish, run)

    def finish(self, now, run):
        self.status[run] = "completed"

    def play(self):
        while self.events and self.events[0][0] < self.end:
            now, _, what, given = heapq.heappop(self.events)
            what(now, *given)
        return self

    def first_rings(self):
        days = {}
        for ring in self.rings:
            days.setdefault(ring.date(), ring)
        return days


@pytest.mark.parametrize("seed", range(10))
def test_it_rings_in_time_every_morning_for_sixty_days(seed):
    github = GitHub(seed, 60).play()
    mornings = github.first_rings()
    assert len(mornings) == 60
    late = [ring for ring in list(mornings.values())[1:] if not "05:20" <= f"{ring:%H:%M}" <= "05:31"]
    assert not late
    assert len(github.status) < 60 * 20


@pytest.mark.parametrize("seed", range(10))
def test_it_comes_back_by_itself_when_a_run_was_lost(seed):
    github = GitHub(seed, 60, lost=0.02).play()
    mornings = list(github.first_rings().values())
    in_time = [ring for ring in mornings if f"{ring:%H:%M}" <= "05:31"]
    assert len(in_time) >= 50  # some nights lose a run, and then GitHub's late timer has to wind up the clock again


def test_the_rooms_add_up_to_any_time_of_a_day():
    assert list(alarm.ROOMS) == sorted(alarm.ROOMS, reverse=True)
    for minutes in range(1, 24 * 60):
        left, visits = minutes, 0
        while left > 0:
            left -= look(at(28, "05:20") - timedelta(minutes=left), at(28, "05:20")).room
            visits += 1
        assert left > -5
        assert visits <= 11


@pytest.fixture
def workshop(monkeypatch):
    """Stands for the program gh and for the clock on the wall."""
    monkeypatch.setenv("GITHUB_RUN_ID", "9")
    for name in ("RING", "BEFORE", "ROOM", "SINCE"):
        monkeypatch.delenv(name, raising=False)

    class Workshop:
        now = datetime(2026, 12, 27, 14, 30)  # in Greenwich, so 20:00 in India

        def __init__(self):
            self.asked, self.runs = [], runs(_9="in_progress")
            self.rooms = [{"name": f"wait-{room}", "protection_rules": [{"wait_timer": room}]} for room in alarm.ROOMS]

        def gh(self, *arguments):
            self.asked.append(arguments)
            return json.dumps(self.runs if arguments[0] == "run" else {"environments": self.rooms})

        def look(self, capsys, **given):
            for name, value in given.items():
                monkeypatch.setenv(name, value)
            assert alarm.main(["look"]) == 0
            return dict(line.split("=") for line in capsys.readouterr().out.splitlines())

    workshop = Workshop()
    monkeypatch.setattr(alarm, "gh", workshop.gh)
    monkeypatch.setattr(alarm, "greenwich", lambda: workshop.now)
    return workshop


def test_it_tells_github_what_to_do(workshop, capsys):
    assert workshop.look(capsys, RING="2026-12-28T05:20:00", BEFORE="7") == {
        "rings": "false",
        "last": "false",
        "ring": "2026-12-28T05:20:00",
        "room": "480",
        "since": "2026-12-27T20:00:00",
    }


def test_it_says_nothing_when_another_clock_is_running(workshop, capsys):
    workshop.runs = runs(_9="in_progress", _5="waiting")
    assert workshop.look(capsys) == {}


def test_it_stops_where_github_has_no_waiting_rooms(workshop, capsys):
    workshop.rooms = [{"name": "github-pages", "protection_rules": []}]
    assert workshop.look(capsys) == {}
    workshop.rooms = [{"name": "wait-480", "protection_rules": []}]  # in a private repository the timers are missing
    assert workshop.look(capsys) == {}


def test_it_waits_only_in_rooms_that_exist(workshop, capsys):
    workshop.rooms = [room for room in workshop.rooms if room["name"] != "wait-480"]
    assert workshop.look(capsys)["room"] == "240"


def test_it_notices_when_a_room_did_not_hold_it_back(workshop, monkeypatch, capsys):
    monkeypatch.setenv("ROOM", "480")
    monkeypatch.setenv("SINCE", "2026-12-27T19:59:30")
    assert alarm.main(["waited"]) == 1
    assert "480" in capsys.readouterr().err
    monkeypatch.setenv("SINCE", "2026-12-27T12:00:00")
    assert alarm.main(["waited"]) == 0


def test_it_builds_its_rooms(workshop):
    assert alarm.main(["rooms"]) == 0
    assert [asked[-1] for asked in workshop.asked] == [f"wait_timer={room}" for room in alarm.ROOMS]
