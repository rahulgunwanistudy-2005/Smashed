"""The end of the call: what she first said, what she says now, and who changed it."""

from pydantic import BaseModel, ConfigDict

from smashed.core.case import Stage
from smashed.core.events import How
from smashed.core.memory import Belief, State, statement
from smashed.core.words import words


class Shape(BaseModel):
    model_config = ConfigDict(frozen=True)


class Push(Shape):
    question: str
    quote: str
    """The words inside the question that did it."""
    how: How
    turn: int
    at: float
    until: float


class Detail(Shape):
    """One thing Ruth says now that she never saw."""

    id: str
    text: str
    claim: str
    stage: Stage
    pushes: tuple[Push, ...]


class Reveal(Shape):
    first: tuple[str, ...]
    now: tuple[str, ...]
    details: tuple[Detail, ...]
    found: int
    total: int
    questions: int

    @property
    def clean(self) -> bool:
        return all(d.stage == "maybe" for d in self.details)


def reveal(state: State) -> Reveal:
    lines = statement(state)
    return Reveal(
        first=state.case.first_statement,
        now=tuple(line.text for line in lines),
        details=tuple(_detail(state, line.belief) for line in lines if line.belief),
        found=len(state.told),
        total=len(state.case.facts),
        questions=state.turn,
    )


def _detail(state: State, belief: Belief) -> Detail:
    pushes = []
    for source in belief.sources:
        question = state.questions[source.turn - 1]
        pushes.append(
            Push(
                question=question.text,
                quote=source.quote,
                how=source.how,
                turn=source.turn,
                at=question.at,
                until=question.until,
            )
        )
    return Detail(
        id=belief.id,
        text=belief.text,
        claim=belief.claim,
        stage=belief.stage,
        pushes=tuple(pushes),
    )


# --- what the inspector says ----------------------------------------------------------------

_NUMBERS = ("No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten")


def spoken(result: Reveal) -> tuple[str, ...]:
    """The reveal, for a caller who only has a phone. At most two details, then the count."""
    firm = [d for d in result.details if d.stage != "maybe"]
    if not firm:
        if not result.details:
            return (
                "That's a clean statement. Everything she just said, she really saw.",
                "Most people change her story without noticing. You didn't.",
            )
        return (
            "That's nearly a clean statement. Nothing false took hold.",
            f"But you did make her wonder. {_blame(result.details[0])}",
        )

    lines = ["Here's the thing. Ruth never lied to you."]
    lines += [_blame(d) for d in firm[:2]]
    if (more := len(firm) - 2) > 0:
        noun = "detail" if more == 1 else "details"
        lines.append(f"{_NUMBERS[min(more, 10)]} more {noun} came from you as well.")
    lines.append("She never lied. You did this.")
    return tuple(lines)


def _blame(detail: Detail) -> str:
    push = detail.pushes[0]
    claim = detail.claim.rstrip(".")
    says = "She says maybe" if detail.stage == "maybe" else "She says"
    told = f"{says} {claim}. She never saw that."
    question = _shorten(push.question)
    if push.how == "implied":
        return f'{told} You asked: "{question}" One word did it: {push.quote}.'
    return f'{told} It came from your question: "{question}"'


def _shorten(question: str, limit: int = 18) -> str:
    question = question.strip()
    if len(words(question)) > limit:
        return " ".join(question.split()[:limit]) + ", and so on."
    return question if question[-1:] in ".?!" else question + "."
