"""The Conversation Relay WebSocket messages we use.

https://www.twilio.com/docs/voice/conversationrelay/websocket-messages
"""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError
from pydantic.alias_generators import to_camel

Message = dict[str, Any]


class Incoming(BaseModel):
    # Twilio may add fields at any time, so extra ones are ignored
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="ignore")


class Setup(Incoming):
    type: Literal["setup"]
    session_id: str
    call_sid: str
    from_: str = Field(default="", alias="from")
    connection_type: Literal["initial", "reconnect"] = "initial"
    custom_parameters: dict[str, str] = Field(default_factory=dict)


class Prompt(Incoming):
    """What the caller said. `last` is false while they are still speaking."""

    type: Literal["prompt"]
    voice_prompt: str = ""
    last: bool = True


class Interrupt(Incoming):
    """The caller cut in. The text is what had been played by then."""

    type: Literal["interrupt"]
    utterance_until_interrupt: str = ""
    duration_until_interrupt_ms: int = 0


class Dtmf(Incoming):
    type: Literal["dtmf"]
    digit: str


class Info(Incoming):
    type: Literal["info"]
    name: str = ""
    value: Any = None


class Problem(Incoming):
    type: Literal["error"]
    description: str = ""


AnyIncoming = Annotated[
    Setup | Prompt | Interrupt | Dtmf | Info | Problem, Field(discriminator="type")
]
_INCOMING: TypeAdapter[AnyIncoming] = TypeAdapter(AnyIncoming)


def parse(raw: str | bytes) -> AnyIncoming | None:
    """The message, or None for one we don't know. Never raises: a call must not drop for this."""
    try:
        return _INCOMING.validate_json(raw)
    except ValidationError:
        return None


def text(token: str, *, last: bool = False, interruptible: bool = True) -> Message:
    return {"type": "text", "token": token, "last": last, "interruptible": interruptible}


def voice(name: str) -> Message:
    """Change who is speaking. Applies to the text sent after it."""
    return {"type": "config", "language": {"ttsProvider": "ElevenLabs", "voice": name}}


def patience(min_silence: int, timeout: int) -> Message:
    """How long the caller may pause before we take it that they have finished."""
    return {
        "type": "config",
        "session": {"turnMinSilence": min_silence, "speechTimeout": timeout},
    }


def end() -> Message:
    return {"type": "end"}
