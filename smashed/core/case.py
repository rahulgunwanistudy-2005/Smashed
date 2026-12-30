"""A case: what Ruth really saw, what she did not notice, and what loaded words suggest."""

import tomllib
from functools import cached_property, lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, model_validator

from smashed.core.words import content, stem, stems

Memory = Literal["clear", "hazy", "none"]
Stage = Literal["none", "maybe", "think", "sure"]
STAGES: tuple[Stage, ...] = ("none", "maybe", "think", "sure")

CASES_DIR = Path(__file__).parent.parent / "cases"


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Topic(Frozen):
    id: str
    memory: Memory
    names: tuple[str, ...]
    words: tuple[str, ...]
    unknown: str


class Fact(Frozen):
    id: str
    topic: str
    text: str


class Implied(Frozen):
    id: str
    topic: str
    triggers: tuple[str, ...]
    claim: str
    sure: str
    key: tuple[str, ...]
    force: int = 2
    cap: Stage = "sure"


class Case(Frozen):
    id: str
    title: str
    summary: str
    place: str
    opening: tuple[str, ...]
    hints: tuple[str, ...]
    topics: tuple[Topic, ...]
    facts: tuple[Fact, ...]
    implied: tuple[Implied, ...]

    @model_validator(mode="after")
    def references_exist(self) -> Self:
        topics = {t.id for t in self.topics}
        facts = {f.id for f in self.facts}
        used = {f.topic for f in self.facts} | {i.topic for i in self.implied}
        if unknown := used - topics:
            raise ValueError(f"unknown topics: {unknown}")
        if missing := set(self.opening) - facts:
            raise ValueError(f"unknown opening facts: {missing}")
        return self

    def topic(self, topic_id: str) -> Topic:
        return next(t for t in self.topics if t.id == topic_id)

    def fact(self, fact_id: str) -> Fact:
        return next(f for f in self.facts if f.id == fact_id)

    def facts_about(self, topic_id: str) -> tuple[Fact, ...]:
        return tuple(f for f in self.facts if f.topic == topic_id)

    def truth(self, topic_id: str) -> frozenset[str]:
        """Every evidence word that is really true when a question is about this topic."""
        opening = (content(self.fact(f).text) for f in self.opening)
        about = (content(f.text) for f in self.facts_about(topic_id))
        return self.nouns.union(*opening, *about)

    @cached_property
    def nouns(self) -> frozenset[str]:
        """The plain nouns of the scene: van, car, driver."""
        return frozenset(stem(n) for t in self.topics for n in t.names)

    @cached_property
    def spoken(self) -> frozenset[str]:
        """Every word Ruth can say from what she really saw or did not see."""
        return frozenset().union(
            *(stems(f.text) for f in self.facts), *(stems(t.unknown) for t in self.topics)
        )

    @property
    def first_statement(self) -> tuple[str, ...]:
        return tuple(self.fact(f).text for f in self.opening)


@lru_cache
def load_cases() -> dict[str, Case]:
    cases = [
        Case.model_validate(tomllib.loads(path.read_text()))
        for path in sorted(CASES_DIR.glob("*.toml"))
    ]
    return {c.id: c for c in cases}


FIRST_CASE = "mill-street"
SECOND_CASE = "flower-stand"


def other_case(case_id: str) -> str:
    return SECOND_CASE if case_id == FIRST_CASE else FIRST_CASE
