"""What the web page is allowed to know, and when."""

from typing import Literal

from pydantic import BaseModel

from smashed.core.case import load_cases, other_case
from smashed.core.events import AnyEvent, Asked, Said
from smashed.core.memory import State, rebuild
from smashed.core.reveal import Reveal, reveal
from smashed.store import Call

Status = Literal["waiting", "live", "closing", "ended"]


class Turn(BaseModel):
    who: Literal["you", "ruth", "inspector"]
    text: str
    turn: int


class CaseView(BaseModel):
    id: str
    title: str
    summary: str
    place: str


class CallView(BaseModel):
    code: str
    channel: str
    status: Status
    case: CaseView
    transcript: tuple[Turn, ...] = ()
    questions_left: int = 0
    reveal: Reveal | None = None
    """Empty until Ruth has given her last statement. Nothing before that may hint at it."""
    recording: bool = False
    next_case: str = ""
    """The same case again, or the other one after a clean statement."""


def view(call: Call, events: list[AnyEvent], speaking: Turn | None, most: int) -> CallView:
    case = load_cases()[call.case_id]
    about = CaseView(id=case.id, title=case.title, summary=case.summary, place=case.place)
    if not events:
        return CallView(
            code=call.code, channel=call.channel, status="waiting", case=about, questions_left=most
        )
    state = rebuild(events)
    transcript = _transcript(events)
    if speaking:
        transcript.append(speaking)
    result = reveal(state) if state.revealed and state.turn else None
    return CallView(
        code=call.code,
        channel=call.channel,
        status=_status(state),
        case=about,
        transcript=tuple(transcript),
        questions_left=max(0, most - state.turn),
        reveal=result,
        next_case=other_case(case.id) if result and result.clean else case.id,
        recording=state.recording is not None,
    )


def _status(state: State) -> Status:
    if state.ended:
        return "ended"
    return "closing" if state.closing else "live"


def _transcript(events: list[AnyEvent]) -> list[Turn]:
    turns: list[Turn] = []
    turn = 0
    for event in events:
        if isinstance(event, Asked):
            turn += 1
            turns.append(Turn(who="you", text=event.text, turn=turn))
        elif isinstance(event, Said):
            if event.text:
                turns.append(Turn(who=event.speaker, text=event.text, turn=turn))
            elif turns and turns[-1].who == "you":
                turns.pop()  # half a question, joined with the next one
    return turns
