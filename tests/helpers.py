from smashed.core.events import AnyEvent, Asked, Read, Said, Started
from smashed.core.memory import State, rebuild
from smashed.voice.rules import read


def interrogate(*questions: str, case: str = "mill-street") -> list[AnyEvent]:
    """Play a whole conversation with the keyless reader and Ruth's written lines."""
    events: list[AnyEvent] = [Started(call_id="test", case_id=case, channel="typed")]
    for number, question in enumerate(questions, start=1):
        at = number * 10.0
        events.append(Asked(text=question, at=at))
        reading = read(rebuild(events).case, question)
        events.append(Read(reading=reading, source="rules", at=at))
        events.append(Said(speaker="ruth", text=answer(rebuild(events)), at=at + 1))
    return events


def answer(state: State) -> str:
    return " ".join(state.answer.lines)


def after(*questions: str, case: str = "mill-street") -> State:
    return rebuild(interrogate(*questions, case=case))
