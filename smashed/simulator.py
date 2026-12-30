"""A stand-in for Twilio Conversation Relay, for development and tests.

It opens the same signed webhook and WebSocket that Twilio does, sends the same messages, and
"plays" Ruth's words at a steady speed so a caller can cut in at an exact word. There is no
sound and no phone call here. Nothing made with it may be shown as one.
"""

import asyncio
import json
import uuid
from collections import deque
from types import TracebackType
from typing import Any, Self
from urllib.parse import urlencode
from xml.etree import ElementTree

import httpx2
from twilio.request_validator import RequestValidator
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed

from smashed.core.words import strip_tags


class SimulatedCall:
    def __init__(
        self, origin: str, auth_token: str, *, caller: str = "+15005550006", speed: float = 60.0
    ) -> None:
        self.origin = origin
        self.sid = f"CA{uuid.uuid4().hex}"
        self.caller = caller
        self.speed = speed
        """How many times faster than speech."""
        self.said: list[str] = []
        """Every reply, as far as it was played."""
        self.sent: list[dict[str, Any]] = []
        """Every message our server sent."""
        self.refused = ""
        self.ended = False
        self._sign = RequestValidator(auth_token)
        self._socket: ClientConnection | None = None
        self._words: deque[str] = deque()
        self._reply_open = False
        self._playing: list[str] = []
        self._idle = asyncio.Event()
        self._tasks: list[asyncio.Task[None]] = []
        self._cut_after: int | None = None
        self._cut = asyncio.Event()
        self._url = ""
        self._call_id = ""

    # --- picking up and hanging up

    async def __aenter__(self) -> Self:
        reply = await self.post("/twilio/voice", {"From": self.caller})
        reply.raise_for_status()
        root = ElementTree.fromstring(reply.text)
        relay = root.find(".//ConversationRelay")
        if relay is None:
            self.refused = root.findtext("Say") or "refused"
            return self
        parameter = relay.find("Parameter")
        self._url = relay.attrib["url"]
        self._call_id = parameter.attrib["value"] if parameter is not None else self.sid
        await self._open("initial")
        return self

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        await self.hang_up()

    async def hang_up(self) -> None:
        for task in self._tasks:
            task.cancel()
        self._tasks = []
        if self._socket:
            await self._socket.close()
            self._socket = None
            await self.post("/twilio/ended", {"SessionStatus": "completed"})

    async def drop(self) -> None:
        """Lose the connection the way a network fault does, without hanging up."""
        assert self._socket
        self._socket.transport.abort()
        await self._socket.wait_closed()

    async def reconnect(self) -> None:
        for task in self._tasks:
            task.cancel()
        # Twilio holds the call, so what it had already been sent goes on playing
        await self._open("reconnect")

    async def post(self, path: str, form: dict[str, str]) -> httpx2.Response:
        form = {"CallSid": self.sid, "CallStatus": "in-progress", **form}
        url = self.origin + path
        headers = {
            "X-Twilio-Signature": self._sign.compute_signature(url, form),
            "Content-Type": "application/x-www-form-urlencoded",
        }
        async with httpx2.AsyncClient(timeout=10) as client:
            return await client.post(url, content=urlencode(form), headers=headers)

    async def _open(self, kind: str) -> None:
        signature = self._sign.compute_signature(self._url, {})
        self._socket = await connect(
            self._url, additional_headers={"X-Twilio-Signature": signature}
        )
        if kind == "initial":
            self._idle.clear()
        self._tasks = [
            asyncio.create_task(self._receive(self._socket)),
            asyncio.create_task(self._play()),
        ]
        await self._tell(
            type="setup",
            sessionId=f"VX{uuid.uuid4().hex}",
            callSid=self.sid,
            **{"from": self.caller},
            connectionType=kind,
            customParameters={"call": self._call_id},
        )

    # --- being the caller

    async def listen(self, timeout: float = 20) -> str:
        """Wait until she stops talking. Returns the last thing said."""
        await asyncio.wait_for(self._idle.wait(), timeout)
        return self.said[-1] if self.said else ""

    async def ask(self, question: str, timeout: float = 20) -> str:
        """Ask a question and hear the whole answer."""
        await self.say(question)
        return await self.listen(timeout)

    async def say(self, text: str) -> None:
        self._idle.clear()
        await self._tell(type="info", name="clientSpeaking", value="on")
        await self._tell(type="prompt", voicePrompt=text[: len(text) // 2], last=False)
        await self._tell(type="info", name="clientSpeaking", value="off")
        await self._tell(type="prompt", voicePrompt=text, lang="en-US", last=True)

    async def cut_in(self, after: int, text: str) -> str:
        """Talk over her once she has said `after` words of the answer to come."""
        self._cut.clear()
        self._cut_after = after
        await asyncio.wait_for(self._cut.wait(), 20)
        heard = self.said[-1]
        await self.say(text)
        return heard

    async def press(self, digit: str) -> None:
        await self._tell(type="dtmf", digit=digit)

    async def send_raw(self, text: str) -> None:
        assert self._socket
        await self._socket.send(text)

    # --- being Twilio

    async def _tell(self, **message: Any) -> None:
        assert self._socket
        await self._socket.send(json.dumps(message))

    async def _receive(self, socket: ClientConnection) -> None:
        try:
            async for raw in socket:
                message = json.loads(raw)
                self.sent.append(message)
                if message["type"] == "text":
                    self._words.extend(strip_tags(message["token"]).split())
                    self._reply_open = not message["last"]
                elif message["type"] == "end":
                    self.ended = True
                    self._idle.set()
                    return
        except ConnectionClosed:
            return

    async def _play(self) -> None:
        """Speak each word in turn, and say so."""
        while True:
            if self._words:
                if not self._playing:
                    self._idle.clear()
                    await self._tell(type="info", name="agentSpeaking", value="on")
                self._playing.append(self._words.popleft())
                await asyncio.sleep(1 / (2.6 * self.speed))
                if self._cut_after is not None and len(self._playing) >= self._cut_after:
                    await self._interrupt()
            elif self._playing and not self._reply_open:
                text = " ".join(self._playing)
                self.said.append(text)
                self._playing = []
                await self._tell(type="info", name="tokensPlayed", value=text)
                await self._tell(type="info", name="agentSpeaking", value="off")
                await asyncio.sleep(0.02)
                if not self._words:
                    self._idle.set()
            else:
                await asyncio.sleep(0.002)

    async def _interrupt(self) -> None:
        heard = " ".join(self._playing)
        self.said.append(heard)
        self._playing = []
        self._words.clear()
        self._reply_open = False
        self._cut_after = None
        await self._tell(
            type="interrupt",
            utteranceUntilInterrupt=heard,
            durationUntilInterruptMs=int(len(heard.split()) / 2.6 * 1000),
        )
        self._cut.set()
