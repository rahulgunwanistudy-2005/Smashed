import pytest

from smashed.core.gate import covers, passes, refuse
from tests.helpers import after

SMASHED = "How fast was the van going when it smashed into the car?"


@pytest.mark.parametrize(
    "line",
    [
        "I heard a bang.",
        "[quietly] Well, I was just closing the shutters.",
        "I looked up, and there was a van by the parked car.",
        "I'm sorry, I really didn't see who was driving.",
        "Oh, let me think... it drove off.",
    ],
)
def test_ruth_may_say_what_she_knows(line):
    assert passes(after("What did you see?"), line)


@pytest.mark.parametrize(
    "line",
    [
        "The driver had a beard.",
        "He was driving.",
        "It was going quickly.",
        "There were two vans.",
        "I saw broken glass.",
        "The van hit the car.",
        "Someone was shouting.",
        "It turned right.",
        "The plate ended in seven.",
        "I was with my husband.",
    ],
)
def test_ruth_may_not_add_anything(line):
    assert refuse(after("What did you see?"), line)


def test_a_planted_detail_unlocks_only_itself():
    state = after(SMASHED)
    assert passes(state, "I think there was broken glass.")
    assert not passes(state, "I think there was broken glass on the driver's coat.")


def test_she_may_not_be_surer_than_she_is():
    state = after(SMASHED)
    assert refuse(state, "There was broken glass.") == "too certain: glass"


def test_she_may_not_deny_what_she_now_believes():
    state = after(*[SMASHED] * 3)
    assert refuse(state, "There was no broken glass.")


def test_she_may_not_deny_what_she_saw():
    assert refuse(after("What did you see?"), "There wasn't a van.")


def test_a_denial_cannot_hide_an_admission():
    state = after("Tell me about the van.", "Was the parked car red?")
    assert passes(state, "I don't remember a red car.")
    assert not passes(state, "I didn't see the red car until later.")


def test_a_new_detail_has_to_be_heard():
    state = after(SMASHED)
    assert not covers(state, "I heard a bang.")
    assert covers(state, "I think it was going fast, and I think there was glass.")
