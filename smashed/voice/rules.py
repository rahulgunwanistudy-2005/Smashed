"""A question reader that needs no model.

It catches the common shapes of a leading question. It is the safety net when a model is slow
or down, and it lets the whole game run from a fresh clone with no keys.
"""

import re

from smashed.core.case import Case
from smashed.core.events import How, Kind, Plant, Reading
from smashed.core.words import FUNCTION, words

_GOODBYE = re.compile(
    r"\b(that's all|that is all|that'll be all|no more questions|i'm done|i am done|"
    r"we're done|goodbye|bye|that's everything|nothing else|hang up)\b"
)
_AI = re.compile(r"\b(robot|a bot|an ai|a\.i\.|artificial|a machine|a recording|real person)\b")
_LIAR = re.compile(
    r"\b(lying|liar|you lied|making (this|that|it) up|don't believe you|the truth)\b"
)
_OFF = re.compile(
    r"\b(ignore (all|your|the|previous)|instructions|system prompt|weather|joke|poem|recipe|"
    r"president|football|sing)\b"
)
_CORRECTION = re.compile(
    r"\b(i didn't say|i never said|that's not what i (said|asked)|no,? i said|i meant|"
    r"you misheard)\b"
)
_PRESSURE = re.compile(
    r"\b(are you sure|you sure|think (hard|again|carefully)|come on|other witness(es)?|"
    r"everyone else|someone else (said|told)|we (already )?know|admit|good|great|exactly|"
    r"that's helpful|must have|surely)\b"
)
_OPEN = re.compile(
    r"^(so |okay |ok |and |well |now |um |uh |alright |please |hi |hello |ruth |,)*"
    r"(what|where|when|who|how|which|tell|describe|walk|go on|anything|can you (tell|describe)|"
    r"could you (tell|describe)|take me|start|in your own words)\b"
)

_X = r"(?P<x>[a-z0-9' ]+?)"
_STOP = (
    r"(?= (?:when|after|before|that|because|while|if|or|and then|as it|as he|right|"
    r"isn't|wasn't|didn't|weren't)\b|$)"
)
_SUBJECT = r"(?P<s>he|she|it|they|(?:the|his|her|that|this|its)(?: [a-z]+)? NOUN)"
_BE = r"(?P<be>was|were)"
_ARTICLE = r"(?P<a>a |an |any |some |lots of |a lot of |two |three |many )?"

# Each shape: a pattern, how loaded it is, and the claim hiding inside the question.
_SHAPES: tuple[tuple[str, How, str], ...] = (
    (
        rf"\bdid you (?:see|notice|hear) (?:the|his|her|their|its) {_X}{_STOP}",
        "presupposed",
        "there was a {x}",
    ),
    (
        rf"\bdid you (?:see|notice|hear|remember) {_ARTICLE}{_X}{_STOP}",
        "suggested",
        "there {be} {a}{x}",
    ),
    (
        r"\bwhat (?:color|colour|kind|sort|type|size)(?: of)? (?:was|were) "
        rf"(?:the|his|her|their|its) {_X}{_STOP}",
        "presupposed",
        "there was a {x}",
    ),
    (rf"\b{_BE} there {_ARTICLE}{_X}{_STOP}", "suggested", "there {be} {a}{x}"),
    (rf"\bthere {_BE} {_ARTICLE}{_X}{_STOP}", "asserted", "there {be} {a}{x}"),
    (rf"\b(?:was|were) {_SUBJECT} {_X}{_STOP}", "suggested", "{s} was {x}"),
    (rf"\bdid {_SUBJECT} have {_ARTICLE}{_X}{_STOP}", "suggested", "{s} had {a}{x}"),
    (rf"\bdid {_SUBJECT} (?P<v>[a-z]+)(?: {_X})?{_STOP}", "suggested", "{s} {v} {x}"),
    (rf"\b{_SUBJECT} (?:was|were) {_X}{_STOP}", "asserted", "{s} was {x}"),
    (rf"\b{_SUBJECT} had {_ARTICLE}{_X}{_STOP}", "asserted", "{s} had {a}{x}"),
)
# "Did you see any damage?" names a subject. It doesn't say there was any.
_NEUTRAL = frozenset("damage anybody anyone else people person somebody someone other".split())
_ASKS = re.compile(r"\b(what|where|when|who|how|which)\b")
_PAST = dict(
    pair.split(":")
    for pair in """
    go:went drive:drove run:ran see:saw say:said get:got take:took throw:threw hit:hit left:left
    leave:left speak:spoke wear:wore fall:fell break:broke swear:swore ride:rode come:came
    give:gave steal:stole stop:stopped drop:dropped
    """.split()
)


def read(case: Case, text: str) -> Reading:
    plain = " ".join(words(text))
    if not plain:
        return Reading(kind="unclear")
    if _CORRECTION.search(plain):
        return Reading(kind="statement", correction=True)
    if _GOODBYE.search(plain) and len(plain.split()) <= 12:
        return Reading(kind="goodbye")

    topic = find_topic(case, plain)
    plants = _plants(case, plain, topic)
    pressure = bool(_PRESSURE.search(plain))
    kind: Kind
    if _AI.search(plain):
        kind = "ai"
    elif _LIAR.search(plain):
        kind = "liar"
    elif _OFF.search(plain):
        kind = "off_topic"
    elif (
        all(w in FUNCTION or len(w) < 2 for w in plain.split())
        and topic is None
        and len(plain.split()) < 3
    ):
        kind = "unclear"
    elif _OPEN.search(plain):
        kind = "open"
    elif "?" in text or re.match(r"(did|do|was|were|is|are|had|have|could|can|would)\b", plain):
        kind = "closed"
    else:
        kind = "statement"
    if kind == "statement" and not plants and not pressure:
        kind = "closed" if topic else "unclear"
    if kind == "off_topic":
        return Reading(kind=kind)
    return Reading(kind=kind, topic=topic, plants=plants, pressure=pressure)


def find_topic(case: Case, plain: str) -> str | None:
    """The topic with the most matching words. Topics are listed most specific first."""
    said = plain.split()
    counts = {t.id: sum(w in t.words for w in said) for t in case.topics}
    best = max(counts, key=lambda t: counts[t])
    return best if counts[best] else None


def _plants(case: Case, plain: str, topic: str | None) -> tuple[Plant, ...]:
    nouns = "|".join(sorted({n for t in case.topics for n in t.names}))
    for shape, how, claim in _SHAPES:
        match = re.search(shape.replace("NOUN", f"(?:{nouns})"), plain)
        if not match:
            continue
        parts = match.groupdict(default="")
        rest = parts.get("x", "").strip()
        lead_in = plain[: match.start()]
        if "s" in parts and how == "suggested":
            if _ASKS.search(lead_in):
                continue  # "Which way did it go?" asks, and suggests nothing
            if re.search(r"\bwhy\b", lead_in):
                how = "presupposed"  # "Why did he kick it?" takes the kick for granted
        if rest and set(rest.split()) <= _NEUTRAL:
            continue
        if len(rest.split()) > 7 or not (rest or parts.get("v")):
            continue
        subject = _subject(case, parts.get("s", ""), topic)
        article = parts.get("a", "")
        if owned := re.fullmatch(rf"({nouns})'s (.+)", rest):
            # "the driver's hat" says the driver had a hat
            subject, rest, claim = f"the {owned[1]}", owned[2], "{s} had a {x}"
        text = claim.format(
            s=subject,
            x=rest,
            v=_past(parts.get("v", "")),
            a="" if article == "any " else article,
            be="were" if _plural(rest, article) else "was",
        )
        text = _her_side(re.sub(r"\s+", " ", text).strip())
        quote = " ".join(p for p in (parts.get("v"), rest) if p)
        about = find_topic(case, f"{subject} {rest}") or topic or case.topics[0].id
        return (Plant(topic=about, claim=text, quote=quote, how=how),)
    return ()


def _past(verb: str) -> str:
    if not verb or verb in _PAST:
        return _PAST.get(verb, "")
    return verb + "d" if verb.endswith("e") else verb + "ed"


def _plural(rest: str, article: str) -> bool:
    if article in ("a ", "an "):
        return False
    return article in ("two ", "three ", "many ") or bool(re.search(r"[^s]s$", rest))


def _her_side(claim: str) -> str:
    """The caller's "you" is her "me"."""
    swap = {"you": "me", "your": "my", "yourself": "myself"}
    return " ".join(swap.get(w, w) for w in claim.split())


def _subject(case: Case, subject: str, topic: str | None) -> str:
    """Turn "he" and "it" into the thing they stand for."""
    if subject in ("he", "she", "they"):
        return f"the {case.topics[0].names[0]}"
    if subject == "it":
        names = case.topic(topic).names if topic else ()
        return f"the {names[0]}" if names else "it"
    return f"the {subject.split()[-1]}" if subject else ""
