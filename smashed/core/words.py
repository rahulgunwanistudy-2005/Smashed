"""Small, predictable word handling. No model, no network."""

import re

_TAG = re.compile(r"\[[^\]]*\]")
_WORD = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")

# Words that carry no evidence. Ruth may always use them. "He", "quickly" and "right" are
# left out on purpose: they would tell the caller who was driving, how fast, and which way.
EVERYDAY = frozenset(
    """
    a an the this that these those there here it its it's i i'm i'd i've i'll me my mine
    myself you your you're you've we us our they them their who what which when where why
    how and or but so because if then than as at by for from in into of off on onto out over
    to up with about around before after again just only very really quite rather too also
    not no nor yes yeah oh um uh er well now still even ever never always maybe perhaps is
    isn't was wasn't were weren't be been being am are aren't do don't does doesn't did
    didn't done have haven't has hasn't had hadn't can can't cannot could couldn't would
    wouldn't should will won't may might must think thought know knew remember remembered
    recall see saw seen look looked hear heard say said saying tell told telling ask asked
    asking mean meant sure certain honest honestly sorry please thank thanks hello okay
    wrong true thing things something anything nothing everything anyone nobody everybody
    all any some much many most little bit lot part one's like way sort kind trying try go
    went gone going come came get got getting let make made give take feel felt seem seemed
    want wanted question questions minute moment second time today yesterday ruth clearly
    exactly properly keep kept hard mind head
    """.split()
)

# Joining words and question scaffolding. Never evidence, never worth quoting.
FUNCTION = frozenset(
    """
    a an the this that these those there here it its it's i you your we they them their he
    she him her his hers who what which when where why how and or but so because if then
    than as at by for from in into of off on onto out over to up with about is isn't was
    wasn't were weren't be been being am are aren't do don't does doesn't did didn't have
    haven't has hasn't had hadn't can can't could couldn't would wouldn't should will won't
    may might must not no yes just really any some also too very see saw seen notice noticed
    remember tell me us my please ruth was go goes going went gone look looks looked like
    happen happened move moving moved
    """.split()
)

HEDGES = frozenset({"maybe", "think", "might", "perhaps", "could", "sure", "guess"})
NEGATIONS = frozenset(
    """
    not no never didn't don't doesn't wasn't weren't isn't couldn't can't cannot nothing
    nobody
    """.split()
)


def strip_tags(text: str) -> str:
    """Remove acting directions such as [whispering]. They are never part of what she said."""
    return re.sub(r"\s+", " ", _TAG.sub(" ", text)).strip()


def words(text: str) -> list[str]:
    return _WORD.findall(strip_tags(text).lower().replace("’", "'"))


def stem(word: str) -> str:
    """Fold plurals and simple verb endings together. Crude on purpose: it must be repeatable."""
    word = word.removesuffix("'s")
    for ending in ("ing", "ed", "es", "s"):
        if word.endswith(ending) and len(word) - len(ending) >= 3 and not word.endswith("ss"):
            word = word[: -len(ending)]
            break
    if len(word) > 3 and word[-1] == word[-2] and word[-1] not in "aeiousl":
        word = word[:-1]
    return word.removesuffix("e") if len(word) > 3 else word


def stems(text: str) -> frozenset[str]:
    return frozenset(stem(w) for w in words(text))


COLOR_STEMS = frozenset(
    stem(c)
    for c in [
        "red",
        "blue",
        "green",
        "white",
        "black",
        "yellow",
        "orange",
        "purple",
        "pink",
        "brown",
        "grey",
        "gray",
        "silver",
        "pale",
    ]
)
_FUNCTION_STEMS = frozenset(stem(w) for w in FUNCTION) | FUNCTION


def content(text: str) -> frozenset[str]:
    """The stems in a sentence that could be evidence."""
    return frozenset(
        stem(w) for w in words(text) if w not in FUNCTION and stem(w) not in _FUNCTION_STEMS
    )


def sentences(text: str) -> list[str]:
    """Split into sentences, keeping any acting direction with the sentence it opens."""
    parts = re.split(r"(?<=[.!?])\s+(?=[\[\"'A-Z])", text.strip())
    return [p.strip() for p in parts if strip_tags(p)]


def phrase(claim: str, prefix: str = "") -> str:
    claim = claim.strip().rstrip(".?!")
    text = f"{prefix} {claim}" if prefix else claim
    return text[0].upper() + text[1:] + "."
