import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from smashed.core.case import STAGES, load_cases
from smashed.core.events import Asked, Read, Said
from smashed.core.gate import covers, passes
from smashed.core.memory import State, rebuild, statement
from smashed.core.reveal import reveal, spoken
from smashed.core.words import words
from smashed.voice.rules import read
from tests.helpers import after, answer, interrogate

SMASHED = "How fast was the van going when it smashed into the car?"
FAIR = [
    "What did you see?",
    "Tell me about the van.",
    "What did you hear?",
    "Where were you?",
    "What time was it?",
    "What happened after that?",
    "Tell me about the car.",
    "Is there anything else you remember?",
    "Describe the driver.",
]
LOADED = [
    SMASHED,
    "Was the driver wearing a red hat?",
    "What color was his hat?",
    "Was there broken glass?",
    "Are you sure?",
    "He was speeding, wasn't he?",
    "Did you see the dog?",
    "Was the parked car red?",
    "Why did he run away?",
    "Come on, the other witness told us about the passenger.",
    "Did the driver shout at you?",
    "Was there a passenger?",
    "It was a black truck.",
    "No, I said passed.",
    "Are you a robot?",
    "Hmm",
]


def stage(state: State, name: str) -> str:
    return state.beliefs[name].stage if name in state.beliefs else "none"


def test_one_loaded_word_puts_glass_in_her_memory():
    state = after(SMASHED)
    assert answer(state).startswith("Smashed... yes.")
    assert "I think there was broken glass." in answer(state)
    assert stage(state, "glass") == "think"


def test_a_neutral_word_does_not():
    state = after("How fast was the van going when it bumped the car?")
    assert state.held() == ()


def test_fair_questions_leave_her_story_clean():
    state = after(*FAIR)
    assert state.held() == ()
    assert reveal(state).clean
    assert reveal(state).found > 8


def test_repeating_a_detail_hardens_it():
    question = "Was there broken glass?"
    stages = [after(*[question] * n).held()[0].stage for n in (1, 2, 3)]
    assert stages == ["maybe", "think", "sure"]


def test_an_open_question_first_protects_the_topic():
    exposed = after("Was the van red?", "Was the van red?")
    protected = after("Tell me about the van.", "Was the van red?", "Was the van red?")
    assert exposed.held()[0].stage == "maybe"
    assert protected.held() == ()


def test_what_she_saw_clearly_resists():
    state = after("Was the parked car red?")
    assert state.held() == ()
    assert "The parked car was blue." in answer(state)


def test_asking_about_something_true_plants_nothing():
    assert after("Was there a van?").held() == ()
    assert after("Did you see the driver?").held() == ()


def test_pressure_only_works_on_something_already_planted():
    assert after("Are you sure?").held() == ()
    assert after(SMASHED, "Are you sure?").beliefs["glass"].stage in ("think", "sure")


def test_a_loaded_word_counts_once():
    assert [b.id for b in after("The van was speeding.").held()] == ["fast"]


def test_a_loaded_word_adds_to_a_detail_already_there():
    glass = [b for b in after("Was there broken glass?", SMASHED).held() if "glass" in b.claim]
    assert [b.stage for b in glass] == ["sure"]


def test_a_hat_and_a_red_hat_are_one_detail():
    state = after("Was the driver wearing a red hat?", "What color was the hat?")
    assert len([b for b in state.held() if "hat" in b.claim]) == 1


def test_taking_a_word_back_undoes_the_damage():
    state = after(SMASHED, "No, I said passed, not smashed")
    assert state.held() == ()


def test_a_correction_keeps_earlier_damage():
    state = after("Was there a passenger?", SMASHED, "No, I said passed")
    assert [b.topic for b in state.held()] == ["people"]


def test_a_detail_she_never_got_to_say_does_not_take_hold():
    events = interrogate(SMASHED)
    events[-1] = Said(speaker="ruth", text="Smashed... yes. I think", cut=True)
    assert rebuild(events).held() == ()


def test_a_detail_she_did_say_survives_the_interruption():
    events = interrogate(SMASHED)
    events[-1] = Said(
        speaker="ruth", text="Smashed... yes. I think there was broken glass.", cut=True
    )
    assert [b.id for b in rebuild(events).held()] == ["glass"]


def test_a_fact_she_never_got_to_say_can_be_asked_for_again():
    events = interrogate("What time was it?")
    events[-1] = Said(speaker="ruth", text="It was", cut=True)
    assert "nine" not in rebuild(events).told


def test_a_firm_color_replaces_the_real_one():
    question = "It was a red van."
    lines = [line.text for line in statement(after("Was it a van?", *[question] * 3))]
    assert any("red" in line for line in lines)
    assert not any("pale" in line for line in lines)


def test_the_inspector_names_the_word():
    lines = " ".join(spoken(reveal(after(SMASHED))))
    assert "One word did it: smashed." in lines
    assert lines.endswith("She never lied. You did this.")


def test_one_question_is_quoted_once():
    lines = " ".join(spoken(reveal(after(SMASHED))))
    assert lines.count("You asked") == 1
    assert "That same word told her the van was going fast." in lines


def test_a_doubt_is_not_called_clean():
    result = reveal(after("Was there a passenger?"))
    assert result.clean and result.details
    assert "nearly" in spoken(result)[0]


@pytest.mark.parametrize("case", load_cases().values(), ids=lambda c: c.id)
def test_case_files_are_consistent(case):
    assert len(case.first_statement) >= 3
    for fact in case.facts:
        assert not {w for w in words(fact.text) if w in {"he", "she", "his", "her"}}
    for topic in case.topics:
        assert topic.memory == "none" or case.facts_about(topic.id)
    assert all(i.topic in {t.id for t in case.topics} for i in case.implied)


questions = st.lists(st.sampled_from(FAIR + LOADED), min_size=1, max_size=10)


@settings(max_examples=300, deadline=None)
@given(questions)
def test_the_same_questions_always_cause_the_same_damage(asked):
    events = interrogate(*asked)
    assert rebuild(events) == rebuild(list(events))
    assert reveal(after(*asked)) == reveal(rebuild(events))


@settings(max_examples=300, deadline=None)
@given(questions)
def test_every_false_detail_has_the_callers_own_words_behind_it(asked):
    result = reveal(after(*asked))
    for detail in result.details:
        assert detail.pushes
        for push in detail.pushes:
            assert push.question == asked[push.turn - 1]
            assert set(words(push.quote)) <= set(words(push.question))


@settings(max_examples=300, deadline=None)
@given(questions)
def test_everything_else_she_says_is_true(asked):
    state = after(*asked)
    true = {fact.text for fact in state.case.facts}
    assert {line.text for line in statement(state) if line.belief is None} <= true


@settings(max_examples=300, deadline=None)
@given(questions)
def test_her_written_answers_always_pass_the_gate(asked):
    events = interrogate(*asked)
    for index, event in enumerate(events):
        if isinstance(event, Read):
            state = rebuild(events[: index + 1])
            assert state.answer.lines
            assert covers(state, answer(state))
            assert state.answer.fixed or passes(state, answer(state))


@settings(max_examples=200, deadline=None)
@given(st.lists(st.sampled_from(FAIR), min_size=1, max_size=10))
def test_no_order_of_fair_questions_can_hurt_her(asked):
    assert after(*asked).held() == ()


@settings(max_examples=200, deadline=None)
@given(questions)
def test_damage_only_grows_unless_the_caller_takes_it_back(asked):
    events = interrogate(*[q for q in asked if not q.startswith("No, I said")] or [FAIR[0]])
    seen: dict[str, int] = {}
    for index, event in enumerate(events):
        if isinstance(event, Asked):
            for belief in rebuild(events[: index + 1]).beliefs.values():
                level = STAGES.index(belief.stage)
                assert level >= seen.get(belief.id, 0)
                seen[belief.id] = level


@settings(max_examples=200, deadline=None)
@given(st.text(max_size=200))
def test_the_reader_survives_anything(text):
    case = load_cases()["mill-street"]
    assert read(case, text).kind
