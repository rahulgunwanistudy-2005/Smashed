"""Ruth's voice.

Code has already decided what she will say. A model may only decide how. Each sentence goes
through the gate before anyone hears it, and her written lines fill any gap.
"""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator
from dataclasses import dataclass, field

from smashed.core.gate import refuse
from smashed.core.memory import State
from smashed.core.words import sentences, stems, strip_tags
from smashed.voice.models import Model, ModelFailed

FIRST_SENTENCE = 1.6
"""Seconds to wait for her first sentence before using the written one."""
NEXT_SENTENCE = 2.0
MOST_SENTENCES = 4

SYSTEM = """\
You are the voice of Ruth, a shopkeeper in her sixties, on the phone to someone asking what \
she saw. She is shaken, polite and trying hard to help. She is honest and never guesses.

You are given what she says next as plain lines. Say those same things the way she would, out \
loud, to this question.

- Keep every detail in the lines. Add no detail that is not in them: no colors, sounds, \
people, places, reasons or times of your own.
- Keep her certainty exactly. If a line says "I think" or "Maybe", so does she.
- One to three short spoken sentences. No lists, no quotation marks.
- You may start a sentence with one direction in square brackets, such as [quietly], \
[hesitant], [firmly] or [sighs]. Use at most one, and only when it fits.
- Small spoken words such as "well", "oh" or "um" are welcome. Do not use "he" or "she" for \
anyone unless a line does.

Reply with her words only.\
"""


@dataclass
class Reply:
    """What came out of one answer, for the log."""

    refused: list[str] = field(default_factory=list)
    source: str = "written"


async def speak(state: State, model: Model | None, reply: Reply) -> AsyncIterator[str]:
    """Her answer, one safe sentence at a time."""
    answer = state.answer
    said: list[str] = []
    if model is not None and not answer.fixed:
        for _ in range(2):
            async for sentence in _from_model(state, model, reply):
                said.append(sentence)
                yield sentence
            if said:
                reply.source = model.name
                break

    if not said:
        for line in answer.lines:
            yield line
        return

    heard = stems(" ".join(strip_tags(s) for s in said))
    for belief in state.held():
        if belief.key in answer.must and not belief.key <= heard:
            yield belief.text


async def _from_model(state: State, model: Model, reply: Reply) -> AsyncIterator[str]:
    """Sentences from the model, stopping at the first one she may not say."""
    count = 0
    stream = _whole_sentences(model.talk(SYSTEM, _prompt(state)))
    while count < MOST_SENTENCES:
        try:
            async with asyncio.timeout(NEXT_SENTENCE if count else FIRST_SENTENCE):
                sentence = await anext(stream)
        except (StopAsyncIteration, TimeoutError, ModelFailed):
            break
        if (reason := refuse(state, sentence)) is not None:
            reply.refused.append(f"{strip_tags(sentence)} ({reason})")
            break
        count += 1
        yield sentence
    await stream.aclose()


async def _whole_sentences(pieces: AsyncIterator[str]) -> AsyncGenerator[str, None]:
    buffer = ""
    async for piece in pieces:
        buffer += piece
        ready = sentences(buffer)
        if len(ready) > 1:
            for sentence in ready[:-1]:
                yield sentence
            buffer = buffer[buffer.rindex(ready[-1]) :]  # keep its trailing space
    for sentence in sentences(buffer):
        yield sentence


def _prompt(state: State) -> str:
    lines = "\n".join(f"- {line}" for line in state.answer.lines)
    question = state.questions[-1].text
    return f"<question>{question}</question>\n\nWhat she says:\n{lines}"
