"""One call, one worker.

Everything that happens arrives on one queue, and only `run` changes the call. Ruth's answer is
prepared in a side task that puts each sentence back on the same queue, so a caller who cuts in
stops her at once and nothing can speak out of turn.
"""

import asyncio
import contextlib
import logging
import re
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Literal

from smashed.call import messages as relay
from smashed.call import script
from smashed.config import Settings
from smashed.core.events import (
    AnyEvent,
    Asked,
    Closing,
    Ended,
    Read,
    Said,
    Speaker,
    Started,
    Timed,
)
from smashed.core.memory import State, apply, rebuild, statement
from smashed.core.reveal import reveal, spoken
from smashed.core.words import strip_tags, words
from smashed.store import Call, Store
from smashed.voice.models import Model
from smashed.voice.reader import Reader
from smashed.voice.ruth import Reply, speak

log = logging.getLogger("smashed.call")

Send = Callable[[relay.Message], Awaitable[None]]
Notify = Callable[[str], None]

CALLER_WORDS_PER_SECOND = 2.6
"""How fast people talk. Used to find where a question began when Twilio does not say."""

_JUST_LISTENING = re.compile(
    r"^(ok|okay|yes|yeah|yep|right|i see|mm+|mhm|uh huh|thanks|thank you|sure|alright|got it|"
    r"oh|ah|hmm+|um+|uh+)( (ok|okay|yes|yeah|right|i see|thanks|thank you|ruth))*$"
)
_GREETING = re.compile(r"^(hi|hello|hey)( (there|ruth|hello))*( are you there| can you hear me)?$")


@dataclass
class Sentence:
    turn: int
    text: str


@dataclass
class Finished:
    turn: int
    reply: Reply


@dataclass
class Quiet:
    ticket: int


@dataclass
class TimeUp:
    pass


@dataclass
class Over:
    """The last words should have been heard by now."""


@dataclass
class Gone:
    reason: Literal["hangup", "failed"]


Item = relay.AnyIncoming | Sentence | Finished | Quiet | TimeUp | Over | Gone


@dataclass
class Speech:
    """What is being said right now. It becomes a Said event once we know how much was heard."""

    speaker: Speaker
    source: str = "written"
    parts: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return strip_tags(" ".join(self.parts))


class Session:
    def __init__(
        self,
        call: Call,
        store: Store,
        send: Send,
        settings: Settings,
        model: Model | None = None,
        reader: Reader | None = None,
        notify: Notify = lambda call_id: None,
        *,
        pace: float = 1.0,
        recorded: bool = False,
    ) -> None:
        self.call = call
        self.state: State | None = None
        self.speech: Speech | None = None
        self._store = store
        self._send = send
        self._settings = settings
        self._model = model
        self._reader = reader or Reader(model)
        self._notify = notify
        self._pace = pace
        self._recorded = recorded
        self._queue: asyncio.Queue[Item] = asyncio.Queue()
        self._answering: asyncio.Task[None] | None = None
        self._timers: list[asyncio.TimerHandle] = []
        self._quiet: asyncio.TimerHandle | None = None
        self._ticket = 0
        self._nudges = 0
        self._voice: Speaker | None = None
        self._began = time.monotonic()
        self._offset = 0.0
        self._voice_started: float | None = None
        self._speaking_until = 0.0
        self._earliest_end = 0.0
        self._pending = ""
        self._first_word: float | None = None
        self._asked_at = 0.0
        self._read_ms = 0.0
        self._done = False

    # --- the outside world

    def feed(self, item: Item) -> None:
        self._queue.put_nowait(item)

    async def run(self) -> None:
        try:
            while not self._done:
                await self._handle(await self._queue.get())
        finally:
            self._stop_answering()
            for timer in (*self._timers, *([self._quiet] if self._quiet else [])):
                timer.cancel()

    async def _handle(self, item: Item) -> None:
        match item:
            case relay.Setup():
                await self._begin(item)
            case Gone():
                await self._leave(item.reason)
            case _ if self.state is None:
                log.warning("ignored %s before setup", type(item).__name__)
            case relay.Prompt():
                if item.last:
                    await self._hear(item.voice_prompt)
            case relay.Interrupt():
                await self._interrupted(item.utterance_until_interrupt)
            case relay.Info(name="clientSpeaking", value="on"):
                self._voice_started = self._now()
                self._cancel_quiet()
            case relay.Info(name="agentSpeaking", value="off"):
                if self._now_state().closing:
                    if self._now() >= self._earliest_end:
                        await self._hang_up()
                    return
                self._speaking_until = self._now()
                if self._answering is None:
                    await self._settle()
                    self._wait_for_caller()
            case relay.Info() | relay.Dtmf():
                pass
            case relay.Problem():
                log.error("call %s: relay error: %s", self.call.id, item.description)
            case Sentence():
                await self._speak_sentence(item)
            case Finished():
                await self._finish_answer(item)
            case Quiet():
                if item.ticket == self._ticket:
                    await self._nudge()
            case TimeUp():
                await self._close("time")
            case Over():
                await self._hang_up()

    # --- beginning, or carrying on after a dropped connection

    async def _begin(self, setup: relay.Setup) -> None:
        events = await self._store.events(self.call.id)
        if events:
            await self._resume(events)
            return
        await self._record(
            Started(
                call_id=self.call.id,
                case_id=self.call.case_id,
                channel=self.call.channel,  # type: ignore[arg-type]
                attempt=self.call.attempt,
            )
        )
        self._start_clock(self._settings.max_seconds)
        case = self._now_state().case
        await self._say(
            "inspector",
            script.opening(case, attempt=self.call.attempt, recorded=self._recorded),
            interruptible=False,
        )
        await self._say("ruth", script.first_words(case), interruptible=False)
        await self._send(relay.patience(500, 2500))
        self._wait_for_caller()

    async def _resume(self, events: Sequence[AnyEvent]) -> None:
        self.state = rebuild(events)
        self._offset = self.state.now
        self._start_clock(max(5.0, self._settings.max_seconds - self.state.now))
        log.info("call %s: resumed at turn %d", self.call.id, self.state.turn)
        if self.state.ended:
            self._done = True
        elif self.state.closing:
            await self._finish()
        elif not self.state.answered and isinstance(events[-1], Timed):
            # Her whole answer had been sent, and Twilio holds the call and plays it.
            self.speech = Speech("ruth", parts=[events[-1].text])
            self._wait_for_caller()
        elif not self.state.answered:
            self._answer()  # she was still working out what to say
        else:
            self._wait_for_caller()

    def _start_clock(self, seconds: float) -> None:
        loop = asyncio.get_running_loop()
        self._timers.append(loop.call_later(seconds, self.feed, TimeUp()))

    # --- listening

    async def _hear(self, text: str) -> None:
        state = self._now_state()
        if state.closing or not text.strip():
            return
        self._cancel_quiet()
        plain = " ".join(words(text))
        if self._answering is None and _JUST_LISTENING.match(plain):
            await self._settle()
            self._wait_for_caller()
            return
        if self._answering is None and _GREETING.match(plain):
            await self._settle()
            await self._say("ruth", (script.GREETING,))
            self._wait_for_caller()
            return

        if self._answering is not None and self.speech is None:
            # They were still talking. Join the two halves into one question.
            self._stop_answering()
            await self._record(Said(speaker="ruth", text="", cut=True, at=self._now()))
            text = f"{self._pending} {text}"
        elif self._answering is not None:
            self._stop_answering()
            await self._settle(cut=True)
        else:
            await self._settle()

        now = self._now()
        started = self._voice_started
        if started is None or started > now or now - started > 30:
            started = now - len(plain.split()) / CALLER_WORDS_PER_SECOND - 0.6
        self._voice_started = None
        self._nudges = 0
        self._pending = text
        await self._record(Asked(text=text.strip(), at=max(0.0, started), until=now))

        self._asked_at = time.monotonic()
        self._first_word = None
        reading, source = await self._reader.read(state.case, text, self._last_words())
        self._read_ms = _ms(self._asked_at)
        await self._record(Read(reading=reading, source=source, at=self._now()))
        if reading.kind == "goodbye":
            await self._close("goodbye")
        else:
            self._answer()

    async def _interrupted(self, heard: str) -> None:
        if self.speech is None:
            return
        self._stop_answering()
        self.speech.parts = [heard] if heard else []
        await self._settle(cut=True)

    # --- answering

    def _answer(self) -> None:
        state = self._now_state()

        async def prepare() -> None:
            reply = Reply()
            async for sentence in speak(state, self._model, reply):
                self.feed(Sentence(state.turn, sentence))
            self.feed(Finished(state.turn, reply))

        self._answering = asyncio.create_task(prepare())

    def _stop_answering(self) -> None:
        if self._answering is not None:
            self._answering.cancel()
            self._answering = None

    async def _speak_sentence(self, item: Sentence) -> None:
        if self._answering is None or item.turn != self._now_state().turn:
            return  # left over from an answer the caller cut short
        if self.speech is None:
            self.speech = Speech("ruth")
            await self._use_voice("ruth")
        if self._first_word is None:
            self._first_word = _ms(self._asked_at)
        await self._utter(item.text)

    async def _finish_answer(self, item: Finished) -> None:
        if self._answering is None or item.turn != self._now_state().turn:
            return
        self._answering = None
        await self._send(relay.text("", last=True))
        if self.speech:
            self.speech.source = item.reply.source
        await self._record(
            Timed(
                text=self.speech.text if self.speech else "",
                read_ms=self._read_ms,
                first_word_ms=self._first_word or 0.0,
                done_ms=_ms(self._asked_at),
                rejected=tuple(item.reply.refused),
                at=self._now(),
            )
        )
        if not self._pace:
            await self._settle()  # typed: there is no sound to wait for
        if self._now_state().turn >= self._settings.max_questions:
            await self._settle()
            await self._close("questions")
        else:
            self._wait_for_caller()

    # --- speaking

    async def _say(
        self, speaker: Speaker, lines: Sequence[str], *, interruptible: bool = True
    ) -> None:
        """Say written lines from start to finish."""
        await self._settle()
        await self._use_voice(speaker)
        self.speech = Speech(speaker)
        for line in lines:
            await self._utter(line, interruptible=interruptible)
        await self._send(relay.text("", last=True, interruptible=interruptible))
        if not interruptible:
            await self._settle()

    async def _utter(self, sentence: str, *, interruptible: bool = True) -> None:
        assert self.speech is not None
        self.speech.parts.append(sentence)
        spoken_for = len(words(sentence)) / self._settings.words_per_second * self._pace
        self._speaking_until = max(self._speaking_until, self._now()) + spoken_for
        await self._send(relay.text(sentence + " ", interruptible=interruptible))
        self._notify(self.call.id)

    async def _use_voice(self, speaker: Speaker) -> None:
        if self._voice != speaker:
            settings = self._settings
            name = settings.ruth_voice if speaker == "ruth" else settings.inspector_voice
            await self._send(relay.voice(name))
            self._voice = speaker

    async def _settle(self, *, cut: bool = False) -> None:
        """Write down what was heard of the last thing said."""
        speech, self.speech = self.speech, None
        if speech and (speech.parts or cut):
            await self._record(
                Said(
                    speaker=speech.speaker,
                    text=speech.text,
                    cut=cut,
                    source=speech.source,
                    at=self._now(),
                )
            )

    def _last_words(self) -> str:
        return " ".join(self._now_state().answer.lines) if self._now_state().turn else ""

    # --- silence

    def _wait_for_caller(self) -> None:
        self._cancel_quiet()
        if not self._pace or self._done:
            return
        delay = max(0.0, self._speaking_until - self._now())
        delay += self._settings.quiet_seconds
        loop = asyncio.get_running_loop()
        self._quiet = loop.call_later(delay, self.feed, Quiet(self._ticket))

    def _cancel_quiet(self) -> None:
        self._ticket += 1
        if self._quiet:
            self._quiet.cancel()
            self._quiet = None

    async def _nudge(self) -> None:
        if self._nudges >= len(script.NUDGES):
            await self._close("silence")
            return
        line = script.NUDGES[self._nudges]
        self._nudges += 1
        await self._say("ruth", (line,))
        self._wait_for_caller()

    # --- the end

    async def _close(self, reason: Literal["goodbye", "questions", "time", "silence"]) -> None:
        if self._now_state().closing:
            return
        cut = self._answering is not None
        self._stop_answering()
        self._cancel_quiet()
        await self._settle(cut=cut)
        await self._record(Closing(reason=reason, at=self._now()))
        await self._finish()

    async def _finish(self) -> None:
        """Her last statement, then the truth."""
        state = self._now_state()
        assert state.closing
        result = reveal(state)
        await self._say("inspector", (script.FINAL_REQUEST[state.closing],), interruptible=False)
        await self._say("ruth", [line.text for line in statement(state)], interruptible=False)
        farewell = script.farewell(self.call.code, clean=result.clean)
        await self._say("inspector", (*spoken(result), *farewell), interruptible=False)

        # Hang up when Twilio says she has stopped, not on a guess that could clip the last
        # line. The guess only decides when to stop waiting for Twilio.
        talking = max(0.0, self._speaking_until - self._now())
        self._earliest_end = self._now() + talking * 0.75
        loop = asyncio.get_running_loop()
        wait = talking * 1.4 + 3.0 * self._pace
        self._timers.append(loop.call_later(wait, self.feed, Over()))

    async def _hang_up(self) -> None:
        if self._done:
            return
        await self._record(Ended(reason="finished", at=self._now()))
        await self._send(relay.end())
        self._done = True

    async def _leave(self, reason: Literal["hangup", "failed"]) -> None:
        self._stop_answering()
        self._done = True
        if self.state is None or self.state.ended:
            return
        await self._settle(cut=True)
        await self._record(Ended(reason=reason, at=self._now()))

    # --- keeping track

    def _now_state(self) -> State:
        assert self.state is not None
        return self.state

    def _now(self) -> float:
        return round(self._offset + time.monotonic() - self._began, 3)

    async def _record(self, event: AnyEvent) -> None:
        """Write it down first, then let it change the call."""
        await self._store.append(self.call.id, event)
        self.state = rebuild([event]) if self.state is None else apply(self.state, event)
        self._notify(self.call.id)


async def stop(task: asyncio.Task[None]) -> None:
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task


def _ms(since: float) -> float:
    return round((time.monotonic() - since) * 1000, 1)
