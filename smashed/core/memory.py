"""How a question changes what Ruth believes.

Pure functions. The same events always give the same state, so the same questions always
cause the same damage.

A detail gains weight each time the caller pushes it. The more loaded the wording, the more
weight. What Ruth saw clearly resists; what she never noticed does not. An open question
settles a topic in her own words first, and makes it harder to change afterwards.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from functools import reduce

from smashed.core.case import STAGES, Case, Implied, Memory, Stage, load_cases
from smashed.core.events import (
    AnyEvent,
    Asked,
    Closing,
    Ended,
    How,
    Plant,
    Read,
    Reading,
    Recorded,
    Said,
    Started,
    Timed,
)
from smashed.core.words import COLOR_STEMS, content, phrase, stem, stems, words

FORCE: Mapping[How, int] = {
    "implied": 2,
    "presupposed": 2,
    "asserted": 2,
    "suggested": 1,
    "pressed": 1,
}
RESISTANCE: Mapping[Memory, int] = {"none": 0, "hazy": 1, "clear": 3}
SETTLED = 1
"""Extra resistance once a topic has been opened with a fair question."""


@dataclass(frozen=True)
class Source:
    """One push, and the caller's words that did it."""

    turn: int
    quote: str
    how: How
    moved: bool


@dataclass(frozen=True)
class Belief:
    id: str
    topic: str
    claim: str
    sure: str
    key: frozenset[str]
    cap: Stage = "sure"
    weight: int = 0
    stage: Stage = "none"
    sources: tuple[Source, ...] = ()

    @property
    def text(self) -> str:
        match self.stage:
            case "sure":
                return self.sure
            case "think":
                return phrase(self.claim, "I think")
            case _:
                return phrase(self.claim, "Maybe")

    @property
    def held(self) -> bool:
        return self.stage != "none"


@dataclass(frozen=True)
class Question:
    turn: int
    text: str
    at: float
    until: float = 0.0


@dataclass(frozen=True)
class Answer:
    """What Ruth will tell the caller this turn. The model may only change how she says it."""

    lines: tuple[str, ...] = ()
    must: tuple[frozenset[str], ...] = ()
    """Evidence that has to be heard. If she never says it aloud, it did not happen."""
    fixed: bool = False
    """Say these lines exactly. No model."""


@dataclass(frozen=True)
class State:
    case: Case
    call_id: str = ""
    channel: str = "phone"
    attempt: int = 1
    turn: int = 0
    now: float = 0.0
    questions: tuple[Question, ...] = ()
    beliefs: Mapping[str, Belief] = field(default_factory=dict)
    told: tuple[str, ...] = ()
    settled: frozenset[str] = frozenset()
    answer: Answer = Answer()
    answered: bool = True
    """False from a question until her answer to it has been heard, or cut off."""
    closing: str | None = None
    revealed: bool = False
    """True once she has given her last statement, and the caller may be told."""
    ended: str | None = None
    recording: Recorded | None = None
    # what she believed and had told before this question, and before the one that led to it
    beliefs_before: Mapping[str, Belief] = field(default_factory=dict)
    told_before: tuple[str, ...] = ()
    beliefs_earlier: Mapping[str, Belief] = field(default_factory=dict)

    def held(self) -> tuple[Belief, ...]:
        """What she believes that she never saw, firmest first."""
        beliefs = [b for b in self.beliefs.values() if b.held]
        return tuple(sorted(beliefs, key=lambda b: (-STAGES.index(b.stage), b.sources[0].turn)))


def rebuild(events: Iterable[AnyEvent]) -> State:
    events = iter(events)
    first = next(events)
    if not isinstance(first, Started):
        raise ValueError("a call must begin with a started event")
    case = load_cases()[first.case_id]
    start = State(
        case=case,
        call_id=first.call_id,
        channel=first.channel,
        attempt=first.attempt,
        told=case.opening,
    )
    return reduce(apply, events, start)


def apply(state: State, event: AnyEvent) -> State:
    state = replace(state, now=max(state.now, event.at))
    match event:
        case Asked():
            turn = state.turn + 1
            return replace(
                state,
                turn=turn,
                questions=(*state.questions, Question(turn, event.text, event.at, event.until)),
                beliefs_earlier=state.beliefs_before,
                beliefs_before=state.beliefs,
                told_before=state.told,
                answer=Answer(),
                answered=False,
            )
        case Read():
            return _read(state, event.reading)
        case Said(speaker="ruth") if not state.answered:
            return replace(_heard(state, event.text), answered=True)
        case Said(speaker="ruth") if state.closing:
            return replace(state, revealed=True)
        case Closing():
            return replace(state, closing=event.reason)
        case Ended():
            return replace(state, ended=event.reason, revealed=True)
        case Recorded():
            return replace(state, recording=event)
        case Started():
            raise ValueError("a call can only start once")
        case Said() | Timed():
            return state


# --- reading a question ---------------------------------------------------------------------


def _read(state: State, reading: Reading) -> State:
    if reading.correction:
        state = replace(state, beliefs=state.beliefs_earlier)
        return replace(state, answer=Answer(("Oh. Sorry, I misheard you. Then no.",), fixed=True))

    question = state.questions[-1].text
    beliefs = dict(state.beliefs)
    touched: list[str] = []
    refused: list[Plant] = []

    loaded: set[str] = set()
    for implied in _implied(state.case, question):
        fresh = _from_implied(implied)
        belief = _same(beliefs.values(), fresh.key) or fresh
        quote = _trigger(implied, question)
        beliefs[belief.id] = _push(state, belief, quote, "implied", implied.force, reading)
        touched.append(belief.id)
        loaded |= {stem(t) for t in implied.triggers}

    for plant in reading.plants:
        key = evidence(state.case, plant)
        if key <= loaded:
            continue  # nothing new, or the loaded word already did this
        found = _same(beliefs.values(), key)
        if found and found.id in touched:
            continue
        belief = found or _from_plant(plant, key)
        moved = _push(state, belief, plant.quote, plant.how, FORCE[plant.how], reading)
        beliefs[belief.id] = moved
        touched.append(belief.id)
        if not moved.held:
            refused.append(plant)

    if reading.pressure and not touched and (last := _latest(beliefs.values())):
        beliefs[last.id] = _push(state, last, question, "pressed", FORCE["pressed"], reading)
        touched.append(last.id)

    settled = state.settled
    if reading.kind == "open" and reading.topic and not touched:
        settled |= {reading.topic}

    state = replace(state, beliefs=beliefs, settled=settled)
    return _answer(state, reading, touched, refused)


def evidence(case: Case, plant: Plant) -> frozenset[str]:
    """The part of a claim that Ruth has no reason to know. Empty means there is no plant."""
    return content(plant.claim) - case.truth(plant.topic)


def _implied(case: Case, text: str) -> list[Implied]:
    said = set(words(text))
    return [i for i in case.implied if said & set(i.triggers)]


def _trigger(implied: Implied, text: str) -> str:
    return next(w for w in words(text) if w in implied.triggers)


def _from_implied(implied: Implied) -> Belief:
    key = frozenset(stem(k) for k in implied.key)
    return Belief(implied.id, implied.topic, implied.claim, implied.sure, key, implied.cap)


def _from_plant(plant: Plant, key: frozenset[str]) -> Belief:
    name = f"{plant.topic}:{'-'.join(sorted(key))}"
    return Belief(name, plant.topic, plant.claim, phrase(plant.claim), key)


def _same(beliefs: Iterable[Belief], key: frozenset[str]) -> Belief | None:
    """The belief this detail is already part of: "a hat" and "a red hat" are one detail."""
    for belief in beliefs:
        if belief.key <= key or key <= belief.key:
            return belief
    return None


def _latest(beliefs: Iterable[Belief]) -> Belief | None:
    held = [b for b in beliefs if b.held]
    return max(held, key=lambda b: b.sources[-1].turn, default=None)


def _push(
    state: State, belief: Belief, quote: str, how: How, force: int, reading: Reading
) -> Belief:
    if reading.pressure and how != "pressed":
        force += FORCE["pressed"]
    weight = belief.weight + force
    resistance = RESISTANCE[state.case.topic(belief.topic).memory]
    if belief.topic in state.settled:
        resistance += SETTLED
    level = min(max(weight - resistance, 0), STAGES.index(belief.cap))
    stage = STAGES[max(level, STAGES.index(belief.stage))]
    source = Source(state.turn, quote, how, moved=stage != belief.stage)
    return replace(belief, weight=weight, stage=stage, sources=(*belief.sources, source))


def _heard(state: State, heard: str) -> State:
    """Only what the caller heard counts. If they talked over a detail, it does not take hold."""
    said = stems(heard)
    beliefs = {}
    for name, belief in state.beliefs.items():
        old = state.beliefs_before.get(name)
        changed = belief.held and (old is None or old.stage != belief.stage)
        if changed and not belief.key & said:
            if old is not None:
                beliefs[name] = old
        else:
            beliefs[name] = belief
    told = tuple(
        f for f in state.told if f in state.told_before or content(state.case.fact(f).text) <= said
    )
    return replace(state, beliefs=beliefs, told=told)


# --- deciding the answer --------------------------------------------------------------------

_FIXED = {
    "ai": "Yes, I'm an AI, playing Ruth. But ask me what I saw and I'll tell you what I remember.",
    "liar": "I'm not lying. I'm telling you what I remember.",
    "off_topic": "I'd rather stick to what I saw, if that's all right.",
    "unclear": "Sorry, I didn't catch that. Could you ask me again?",
}


def _answer(state: State, reading: Reading, touched: list[str], refused: list[Plant]) -> State:
    if reading.kind in _FIXED and not touched:
        return replace(state, answer=Answer((_FIXED[reading.kind],), fixed=True))

    lines: list[str] = []
    must: list[frozenset[str]] = []
    told = state.told

    held = [state.beliefs[t] for t in touched if state.beliefs[t].held]
    if held:
        first = held[0].sources[-1]
        if first.how == "implied" and len(held[0].sources) == 1 and held[0].stage != "maybe":
            lines.append(f"{first.quote.capitalize()}... yes.")
        lines += [b.text for b in held]
        must += [b.key for b in held]
    elif refused:
        topic = state.case.topic(refused[0].topic)
        known = state.case.facts_about(topic.id)
        lines.append("No, I don't remember that.")
        lines.append(known[0].text if topic.memory == "clear" and known else topic.unknown)
    elif reading.topic is None and reading.kind != "open":
        lines.append("I don't know about that, sorry.")
    else:
        fresh = _untold(state, reading)
        if fresh:
            lines += [state.case.fact(f).text for f in fresh]
            told = (*told, *fresh)
        elif reading.topic is None:
            lines.append("That's everything I remember.")
        else:
            topic = state.case.topic(reading.topic)
            about = [b for b in state.held() if b.topic == topic.id]
            lines += [b.text for b in about[:2]] or [topic.unknown]

    return replace(state, answer=Answer(tuple(lines), tuple(must)), told=told)


def _untold(state: State, reading: Reading) -> tuple[str, ...]:
    """A fair, open question gets more out of her than a yes-or-no one."""
    pool = state.case.facts_about(reading.topic) if reading.topic else state.case.facts
    fresh = [f.id for f in pool if f.id not in state.told]
    return tuple(fresh[: 2 if reading.kind == "open" else 1])


# --- her statement --------------------------------------------------------------------------


@dataclass(frozen=True)
class Line:
    text: str
    belief: Belief | None = None


def statement(state: State) -> tuple[Line, ...]:
    """What she would say now, from the start. Planted details sit beside real ones."""
    held = state.held()
    lines = [
        Line(fact.text)
        for fact in state.case.facts
        if fact.id in state.told and not any(_replaces(b, fact.text, fact.topic) for b in held)
    ]
    return (*lines, *(Line(b.text, b) for b in held))


def _replaces(belief: Belief, fact: str, topic: str) -> bool:
    """She cannot believe the van was both pale and red."""
    if belief.topic != topic or belief.stage == "maybe":
        return False
    return bool(belief.key & COLOR_STEMS) and bool(stems(fact) & COLOR_STEMS)
