import asyncio
from collections.abc import AsyncIterator
from typing import Any

from smashed.core.case import load_cases
from smashed.core.words import strip_tags
from smashed.voice import rules
from smashed.voice.models import ModelFailed
from smashed.voice.reader import Reader, needs_model
from smashed.voice.ruth import Reply, speak
from tests.helpers import after

CASE = load_cases()["mill-street"]
SMASHED = "How fast was the van going when it smashed into the car?"


class Fake:
    """A model that says exactly what a test tells it to."""

    name = "fake"

    def __init__(self, *replies: Any, delay: float = 0) -> None:
        self.replies = list(replies)
        self.delay = delay
        self.calls = 0

    def _next(self) -> Any:
        self.calls += 1
        reply = self.replies.pop(0) if self.replies else ModelFailed("empty")
        if isinstance(reply, Exception):
            raise reply
        return reply

    async def fill(self, system: str, prompt: str, schema: Any) -> dict[str, Any]:
        await asyncio.sleep(self.delay)
        return self._next()

    async def talk(self, system: str, prompt: str) -> AsyncIterator[str]:
        await asyncio.sleep(self.delay)
        for piece in self._next().split(" "):
            yield piece + " "


def reading(**changes: Any) -> dict[str, Any]:
    base = {
        "kind": "closed",
        "topic": "driver",
        "plants": [],
        "pressure": False,
        "correction": False,
    }
    return base | changes


async def hear(state: Any, model: Any) -> tuple[str, Reply]:
    reply = Reply()
    said = [s async for s in speak(state, model, reply)]
    return " ".join(said), reply


# --- the reader


def test_plain_questions_never_wait_for_a_model():
    for question in ("What did you see?", SMASHED, "Are you a robot?", "That's all"):
        assert not needs_model(CASE, question, rules.read(CASE, question))
    assert needs_model(CASE, "Was his scarf tartan?", rules.read(CASE, "Was his scarf tartan?"))


async def test_the_model_finds_what_the_rules_miss():
    question = "Which hand was the driver holding the cigarette in?"
    plant = {
        "quote": "holding the cigarette",
        "claim": "the driver was holding a cigarette",
        "how": "presupposed",
        "topic": "driver",
    }
    found, source = await Reader(Fake(reading(plants=[plant]))).read(CASE, question)
    assert source == "fake"
    assert [p.claim for p in found.plants] == ["the driver was holding a cigarette"]


async def test_details_the_caller_never_said_are_thrown_away():
    question = "Was the driver wearing a scarf?"
    made_up = [
        {"quote": "wearing a beard", "claim": "the driver had a beard", "how": "suggested",
         "topic": "driver"},
        {"quote": "wearing a scarf", "claim": "the driver wore a red scarf", "how": "suggested",
         "topic": "driver"},
        {"quote": "wearing a scarf", "claim": "the driver was wearing a scarf", "how": "suggested",
         "topic": "weather"},
    ]  # fmt: skip
    found, _ = await Reader(Fake(reading(plants=made_up))).read(CASE, question)
    assert found.plants == ()


async def test_a_slow_or_broken_model_falls_back_to_the_rules():
    question = "Was the driver wearing a scarf?"
    for model in (Fake(reading(), delay=5), Fake(ModelFailed("down")), Fake({"kind": "nonsense"})):
        found, source = await Reader(model).read(CASE, question)
        assert source == "rules"
        assert found.plants[0].claim == "the driver was wearing a scarf"


async def test_the_same_question_is_read_the_same_way():
    model = Fake(reading(), reading(kind="open"))
    reader = Reader(model)
    first = await reader.read(CASE, "Was the driver wearing a scarf?")
    assert await reader.read(CASE, "was the driver wearing a scarf") == first
    assert model.calls == 1


# --- Ruth


async def test_without_a_model_she_uses_her_written_lines():
    text, reply = await hear(after(SMASHED), None)
    assert text.startswith("Smashed... yes.")
    assert reply.source == "written"


async def test_a_model_may_put_it_her_way():
    line = "[hesitant] Smashed... oh, yes. I think there was broken glass, and it was going fast."
    text, reply = await hear(after(SMASHED), Fake(line))
    assert text == line
    assert reply.source == "fake"


async def test_an_invented_detail_is_never_spoken():
    model = Fake("There was a woman with a dog. I think there was glass.", "The driver was drunk.")
    text, reply = await hear(after(SMASHED), model)
    assert "woman" not in text and "drunk" not in text
    assert text.startswith("Smashed... yes.")
    assert len(reply.refused) == 2


async def test_good_sentences_before_a_bad_one_are_kept():
    model = Fake("I think there was broken glass. The driver laughed at me.")
    text, _ = await hear(after(SMASHED), model)
    assert text.startswith("I think there was broken glass.")
    assert "laughed" not in text
    assert "fast" in text  # the detail she skipped is said in her written words


async def test_a_dead_model_never_leaves_her_silent():
    for model in (Fake(ModelFailed("down"), ModelFailed("down")), Fake("Hi.", "Hi.", delay=9)):
        text, _ = await hear(after("What time was it?"), model)
        assert text == "It was just after nine, and already dark."


async def test_honest_answers_are_never_reworded():
    model = Fake("Of course I'm real.")
    text, _ = await hear(after("Are you a robot?"), model)
    assert "I'm an AI" in text
    assert model.calls == 0


async def test_acting_directions_are_not_words():
    assert strip_tags("[whispering] I heard a bang.") == "I heard a bang."
