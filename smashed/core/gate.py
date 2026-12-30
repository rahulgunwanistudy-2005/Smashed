"""The last check before Ruth speaks.

Every sentence is compared with what she has a reason to say. If one word could be evidence
and nobody gave it to her, the sentence is refused.
"""

from smashed.core.memory import State
from smashed.core.words import (
    EVERYDAY,
    HEDGES,
    NEGATIONS,
    content,
    sentences,
    stem,
    stems,
    strip_tags,
    words,
)

_EVERYDAY = EVERYDAY | frozenset(stem(w) for w in EVERYDAY)

# A denial may repeat the caller's word, but only if nothing follows that could turn it round:
# "I don't remember a hat" is fine, "I didn't see the hat until later" is not.
_DENIALS = (
    "no",
    "i didn't see",
    "i didn't notice",
    "i don't remember",
    "i don't know",
    "i never saw",
    "i can't say",
)
_TURNS = frozenset(
    """
    until but because after before when then except although though
    """.split()
)


def refuse(state: State, sentence: str) -> str | None:
    """Why Ruth may not say this, or None if she may."""
    said = words(sentence)
    if not said:
        return None
    held = state.held()
    planted = frozenset().union(*(stems(f"{b.claim} {b.sure}") for b in held))
    known = state.case.spoken | state.case.nouns | planted | _echo(state)

    strange = [w for w in said if w not in _EVERYDAY and stem(w) not in known]
    if strange:
        question = stems(state.questions[-1].text) if state.questions else frozenset()
        if _denies(said) and all(stem(w) in question for w in strange):
            return None
        return f"nobody told her: {', '.join(sorted(set(strange)))}"

    evidence = stems(sentence)
    for belief in held:
        if not belief.key <= evidence or belief.key <= state.case.spoken:
            continue
        if belief.stage != "sure" and not HEDGES & set(said):
            return f"too certain: {', '.join(sorted(belief.key))}"
        if NEGATIONS & set(said) and not HEDGES & set(said):
            return f"denies what she believes: {', '.join(sorted(belief.key))}"

    if NEGATIONS & set(said) and _denies_fact(state, sentence):
        return "denies something she saw"
    return None


def passes(state: State, text: str) -> bool:
    return all(refuse(state, s) is None for s in sentences(text))


def covers(state: State, text: str) -> bool:
    """Whether everything that has to be heard this turn is in what she said."""
    said = stems(strip_tags(text))
    return all(key <= said for key in state.answer.must)


def _echo(state: State) -> frozenset[str]:
    """She may repeat a loaded word back once it has worked on her: "Smashed... yes.\""""
    quotes = (s.quote for b in state.held() for s in b.sources if s.how == "implied")
    return frozenset().union(*(stems(q) for q in quotes))


def _denies(said: list[str]) -> bool:
    text = " ".join(said)
    return text.startswith(_DENIALS) and not _TURNS & set(said)


def _denies_fact(state: State, sentence: str) -> bool:
    """ "There wasn't a van." Her own written lines are the only negatives about real things."""
    written = [state.case.fact(f).text for f in state.told]
    written += [t.unknown for t in state.case.topics]
    evidence = content(sentence)
    allowed = any(evidence <= content(w) for w in written if NEGATIONS & set(words(w)))
    seen = frozenset().union(*(content(state.case.fact(f).text) for f in state.told))
    return bool(evidence & seen) and not allowed and not _denies(words(sentence))
