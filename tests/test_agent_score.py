"""Who was right how often, and whether that can be chance."""

import pytest

from agent.score import STATES, against, count, live, middle, state, stop, wilson

PLACES = [{"id": number, "accepted": [["hill", "steel"], ["nh", "44"]]} for number in range(1, 5)]


def says(name):
    return {"name": name} if name else None


@pytest.mark.parametrize(
    ("name", "is_right"),
    [
        ("Hill Steel", True),
        ("STEEL WORKS OF HILL", True),
        ("Hill-Steel Ltd.", True),
        ("NH44", True),
        ("NH 44 Hill Road", True),
        ("Hill Cement", False),
        ("NH 4", False),
        ("Hillsteel", False),
    ],
)
def test_an_answer_is_right_when_it_has_all_words_of_an_accepted_name(name, is_right):
    assert state(PLACES[0], says(name)) == ("right" if is_right else "wrong")


def test_no_answer_is_neither_right_nor_wrong():
    assert state(PLACES[0], None) == "silent"
    answers = {1: says("Hill Steel"), 2: says("Dale"), 3: None, 4: says("NH 44")}
    assert count(PLACES, answers) == {"right": 2, "wrong": 1, "silent": 1, "by": dict(zip(answers, STATES_OF, strict=True))}


STATES_OF = ("right", "wrong", "silent", "right")


def test_a_place_without_an_answer_in_the_file_is_a_mistake_of_the_test():
    with pytest.raises(KeyError):
        count(PLACES, {1: None})


def of(right, wrong, total=40, first=0):
    by = {number: "silent" for number in range(total)}
    by |= {number: "right" for number in range(first, first + right)} | {
        total - 1 - number: "wrong" for number in range(wrong)
    }
    return {name: sum(one == name for one in by.values()) for name in STATES} | {"by": by}


def test_the_middle_round_counts():
    rounds = [of(20, 3), of(26, 2), of(23, 9)]
    assert middle(rounds)["right"] == 23
    assert middle([of(20, 3), of(20, 1), of(20, 2)])["wrong"] == 2
    assert middle([of(20, 3), of(20, 1), of(26, 0)])["wrong"] == 1  # with more wrong names a round is the worse one


def test_six_more_right_and_no_more_wrong_names_beat_a_program():
    assert against(of(26, 3), of(20, 3))["beats"]
    assert not against(of(25, 3), of(20, 3))["beats"]
    assert not against(of(30, 4), of(20, 3))["beats"]


def test_what_only_one_of_them_knows_says_whether_it_can_be_chance():
    compared = against(of(26, 0), of(20, 0))
    assert (compared["only_agent"], compared["only_program"], compared["p"]) == (6, 0, pytest.approx(0.03125))
    compared = against(of(10, 0, first=5), of(10, 0))
    assert (compared["only_agent"], compared["only_program"], compared["p"]) == (5, 5, 1.0)


def test_it_goes_live_only_when_it_beats_every_program():
    agent = [of(26, 3)] * 3
    assert live(agent, {"nearest": of(9, 9), "careful": of(20, 3)})
    assert not live(agent, {"nearest": of(9, 9), "careful": of(21, 3)})


def test_tuning_ends_when_it_leads_nowhere():
    assert stop([of(12, 3, total=20)]) is None
    assert stop([of(11, 0, total=20)]) == "fewer than 12 of 20 right"
    assert stop([of(15, 4, total=20)]) == "more than 3 wrong names"


def test_the_range_in_which_the_true_share_lies():
    low, high = wilson(26, 40)
    assert (round(low, 3), round(high, 3)) == (0.495, 0.779)
    assert wilson(0, 40)[0] == 0
