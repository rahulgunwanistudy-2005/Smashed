"""The switchboard: who may call, which case they get, and who is watching."""

import asyncio
import hashlib
import hmac
import logging
import uuid
from collections import defaultdict
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import suppress

from smashed.call import messages as relay
from smashed.call.session import Gone, Session
from smashed.config import Settings
from smashed.core.case import FIRST_CASE, SECOND_CASE, load_cases
from smashed.core.events import AnyEvent, Ended
from smashed.core.memory import rebuild
from smashed.core.reveal import reveal
from smashed.store import Call, Store, new_code, now
from smashed.view import CallView, Turn, view
from smashed.voice.models import Model
from smashed.voice.reader import Reader

log = logging.getLogger("smashed.desk")

RECONNECT_GRACE = 15.0
"""Seconds to wait for Twilio to reconnect before we call it a hang-up."""


class Refused(Exception):
    """A caller we can't take. The message is said to them."""


class Desk:
    def __init__(self, store: Store, settings: Settings, model: Model | None) -> None:
        self.store = store
        self.settings = settings
        self.model = model
        self._reader = Reader(model)
        self._live: dict[str, Session] = {}
        self._workers: dict[str, asyncio.Task[None]] = {}
        self._watching: defaultdict[str, set[asyncio.Event]] = defaultdict(set)

    # --- taking a call

    def hash_caller(self, number: str) -> str:
        key = self.settings.caller_hash_key.get_secret_value().encode()
        return hmac.new(key, number.encode(), hashlib.sha256).hexdigest()[:32]

    async def accept(
        self, caller: str, channel: str, *, call_id: str = "", case_id: str = "", code: str = ""
    ) -> Call:
        """Check every limit, then open a new call."""
        if call_id and (known := await self.store.by_id(call_id)):
            return known  # Twilio asked twice about one call
        s = self.settings
        if await self.store.paused():
            raise Refused("Ruth isn't taking calls right now. Please try again later.")
        if len(self._live) >= s.max_calls_at_once:
            raise Refused("Ruth is on another call. Please try again in a few minutes.")
        if await self.store.count_since(now() - 86_400) >= s.max_calls_per_day:
            raise Refused("Ruth has talked all day. Please call back tomorrow.")
        mine = self.hash_caller(caller)
        before = await self.store.by_caller(mine)
        today = [c for c in before if c.created >= now() - 86_400]
        if len(today) >= s.max_calls_per_caller:
            raise Refused("You've called a lot today. Please call back tomorrow.")

        if case_id not in load_cases():
            case_id = await self._next_case(before)
        for _ in range(20):
            call = Call(
                id=call_id or f"web-{uuid.uuid4().hex}",
                code=code or new_code(),
                caller=mine,
                channel=channel,
                case_id=case_id,
                attempt=1 + sum(c.case_id == case_id for c in before),
                created=now(),
            )
            if await self.store.create(call):
                return call
            code = ""
        raise RuntimeError("no free case number")

    async def _next_case(self, before: list[Call]) -> str:
        """The same case again until they get a clean statement, then the other one."""
        for call in before:
            events = await self.store.events(call.id)
            if not events or not (state := rebuild(events)).turn:
                continue
            if not reveal(state).clean:
                return call.case_id
            return SECOND_CASE if call.case_id == FIRST_CASE else FIRST_CASE
        return FIRST_CASE

    # --- running it

    async def connect(
        self, call: Call, send: Callable[[relay.Message], Awaitable[None]], *, typed: bool = False
    ) -> Session:
        """Start a call, or pick one up after its connection dropped."""
        await self._drop(call.id)
        session = Session(
            call,
            self.store,
            send,
            self.settings,
            self.model,
            self._reader,
            self.changed,
            pace=0.0 if typed else 1.0,
            recorded=not typed,
        )
        self._live[call.id] = session
        self._workers[call.id] = asyncio.create_task(self._work(call.id, session))
        return session

    async def _work(self, call_id: str, session: Session) -> None:
        try:
            await session.run()
        except Exception:
            log.exception("call %s failed", call_id)
            with suppress(Exception):
                await self.store.append(call_id, Ended(reason="failed"))
        finally:
            if self._live.get(call_id) is session:
                del self._live[call_id]
                self._workers.pop(call_id, None)
            self.changed(call_id)

    async def _drop(self, call_id: str) -> None:
        self._live.pop(call_id, None)
        if worker := self._workers.pop(call_id, None):
            worker.cancel()
            with suppress(asyncio.CancelledError):
                await worker

    def disconnected(self, call_id: str, session: Session) -> None:
        """The line dropped. Twilio may be back in a moment, so don't end the call yet."""

        def give_up() -> None:
            if self._live.get(call_id) is session:
                session.feed(Gone("hangup"))

        asyncio.get_running_loop().call_later(RECONNECT_GRACE, give_up)

    def hung_up(self, call_id: str, *, failed: bool) -> None:
        if session := self._live.get(call_id):
            session.feed(Gone("failed" if failed else "hangup"))

    def session(self, call_id: str) -> Session | None:
        return self._live.get(call_id)

    async def close(self) -> None:
        for call_id in list(self._live):
            await self._drop(call_id)

    # --- watching it

    def changed(self, call_id: str) -> None:
        for watcher in self._watching[call_id]:
            watcher.set()

    async def look(self, call: Call) -> CallView:
        events: list[AnyEvent] = await self.store.events(call.id)
        speaking = None
        session = self._live.get(call.id)
        if session and session.speech and session.speech.text and session.state:
            speech = session.speech
            speaking = Turn(who=speech.speaker, text=speech.text, turn=session.state.turn)
        return view(call, events, speaking, self.settings.max_questions)

    async def watch(self, call: Call) -> AsyncIterator[CallView | None]:
        """Every change to a call as it happens. None now and then, to keep the line open."""
        watcher = asyncio.Event()
        self._watching[call.id].add(watcher)
        try:
            while True:
                watcher.clear()
                seen = await self.look(call)
                yield seen
                if seen.status == "ended":
                    return
                while not watcher.is_set():
                    try:
                        await asyncio.wait_for(watcher.wait(), 15)
                    except TimeoutError:
                        yield None
        finally:
            self._watching[call.id].discard(watcher)
            if not self._watching[call.id]:
                del self._watching[call.id]
