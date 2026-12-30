"""Everything that happens on a call, as an append-only list.

A call's state is never stored. It is always rebuilt from these.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

Speaker = Literal["ruth", "inspector"]
Kind = Literal[
    "open",  # "What did you see?"
    "closed",  # "Was the van moving?"
    "statement",  # "He was speeding."
    "ai",  # "Are you a robot?"
    "liar",  # "You're lying."
    "off_topic",
    "unclear",
    "goodbye",
]
How = Literal[
    "implied",  # a loaded word: "smashed"
    "presupposed",  # "What color was his hat?"
    "asserted",  # "He had a hat."
    "suggested",  # "Was there a hat?"
    "pressed",  # "Are you sure?"
]


class Event(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    at: float = 0.0
    """Seconds since the call was answered."""


class Plant(BaseModel):
    """A detail the caller put into a question. `quote` is always the caller's own words."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    topic: str
    claim: str
    quote: str
    how: How


class Reading(BaseModel):
    """What a question asks and what it quietly assumes."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    kind: Kind
    topic: str | None = None
    plants: tuple[Plant, ...] = ()
    pressure: bool = False
    correction: bool = False
    """The caller took their last words back: "No, I said passed, not smashed"."""


class Started(Event):
    type: Literal["started"] = "started"
    call_id: str
    case_id: str
    channel: Literal["phone", "browser", "typed"]
    attempt: int = 1


class Asked(Event):
    """`at` is when the caller began to speak, so the reveal can play the question back."""

    type: Literal["asked"] = "asked"
    text: str
    until: float = 0.0


class Read(Event):
    type: Literal["read"] = "read"
    reading: Reading
    source: str
    """Which reader produced this: a model name, or "rules"."""


class Said(Event):
    """What the caller actually heard. If they cut in, `text` stops where the sound stopped."""

    type: Literal["said"] = "said"
    speaker: Speaker
    text: str
    cut: bool = False
    source: str = "written"


class Closing(Event):
    type: Literal["closing"] = "closing"
    reason: Literal["goodbye", "questions", "time", "silence"]


class Ended(Event):
    type: Literal["ended"] = "ended"
    reason: Literal["finished", "hangup", "failed", "limit"]


class Timed(Event):
    """How long one answer took, in milliseconds from the caller's final words."""

    type: Literal["timed"] = "timed"
    text: str
    """All of it, as sent. What was heard is in the Said event that follows."""
    read_ms: float
    first_word_ms: float
    done_ms: float
    rejected: tuple[str, ...] = ()
    """Sentences the gate refused, kept so we can measure it."""


class Recorded(Event):
    type: Literal["recorded"] = "recorded"
    sid: str
    offset: float = 0.0
    """Seconds between the call being answered and the recording starting."""


AnyEvent = Annotated[
    Started | Asked | Read | Said | Closing | Ended | Timed | Recorded,
    Field(discriminator="type"),
]
EVENT: TypeAdapter[AnyEvent] = TypeAdapter(AnyEvent)
